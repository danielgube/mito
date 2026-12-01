"""Sitios de confianza de un profile y raíces en el almacén de Windows del usuario.

Un profile puede declarar `trust`: una lista de URL HTTPS que su entorno necesita
(repositorios, registros, servidores internos). MITO las comprueba por su misma
ruta de red (proxy de config.properties incluido) y contra el almacén de Windows,
que es el que usan su Python, schannel y, con Windows-ROOT, las JVM. Si un sitio
presenta una cadena cuya raíz Windows no conoce, se ofrece instalar esa raíz en
Usuario actual → Entidades de certificación raíz de confianza, sin administrador.

Nada se instala sin una acción explícita: el diálogo muestra sujeto, caducidad y
huella SHA-256, y Windows pide además su propia confirmación. Sólo se instala la
raíz autofirmada que el servidor envía; si no la envía, se indica (`incomplete`).
Las raíces instaladas por MITO se registran en core/state/trust.json para poder
quitarlas sin tocar ninguna otra. Es la única escritura de MITO en el almacén de
certificados y siempre es explícita.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import urllib.parse
import urllib.request

from .i18n import tr
from .storage import YitoError, read_json, write_json

STATE = 'core/state/trust.json'
# Códigos de OpenSSL que significan «la CA no es de confianza aquí»: emisor local
# desconocido, raíz autofirmada en la cadena o certificado autofirmado.
UNTRUSTED_CODES = {2, 18, 19, 20}
MAX_URLS = 64


def normalize(values):
    """Lista de URL https://host[:puerto] sin duplicados; acepta 'host' sin esquema."""
    if not isinstance(values, list) or len(values) > MAX_URLS:
        raise YitoError(tr('trust debe ser una lista de hasta {p1} URL HTTPS', p1=MAX_URLS))
    result = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            raise YitoError(tr('URL de confianza no válida: {p1}', p1=value))
        text = value.strip()
        if '://' not in text:
            text = 'https://' + text
        parsed = urllib.parse.urlsplit(text)
        try:
            port = parsed.port
        except ValueError:
            port = -1
        if (parsed.scheme.lower() != 'https' or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or port == -1 or any(c.isspace() for c in text)):
            raise YitoError(tr('URL de confianza no válida: {p1}', p1=value))
        url = f'https://{parsed.hostname.lower()}' + (f':{port}' if port and port != 443 else '')
        if url not in result:
            result.append(url)
    return result


def urls(data):
    """Sitios de confianza de un profile ya leído."""
    return normalize(data.get('trust', []))


@dataclass
class Certificate:
    der: bytes
    subject: str = ''
    issuer: str = ''
    expires: str = ''
    self_signed: bool = False

    @property
    def sha256(self):
        return hashlib.sha256(self.der).hexdigest().upper()

    @property
    def sha1(self):
        return hashlib.sha1(self.der).hexdigest().upper()


@dataclass
class Result:
    """state: trusted, untrusted (raíz instalable en `root`), incomplete o error."""
    url: str
    state: str
    message: str = ''
    chain: list = field(default_factory=list)

    @property
    def root(self):
        top = self.chain[-1] if self.chain else None
        return top if self.state == 'untrusted' and top is not None and top.self_signed else None


def proxy_for(root, host):
    """(host, puerto) del proxy HTTPS que usa MITO para host, o None si va directo."""
    from .network import proxy_environment
    environment = proxy_environment(root, os.environ)
    proxies = urllib.request.getproxies()
    for key, value in environment.items():
        if key.lower() in ('https_proxy', 'no_proxy'):
            proxies[key.lower().removesuffix('_proxy')] = value
    proxy = proxies.get('https')
    if not proxy or urllib.request.proxy_bypass_environment(host, proxies):
        return None
    parsed = urllib.parse.urlsplit(proxy if '://' in proxy else 'http://' + proxy)
    return parsed.hostname, parsed.port or 80


def connect(root, host, port, timeout):
    via = proxy_for(root, host)
    sock = socket.create_connection(via or (host, port), timeout=timeout)
    if not via:
        return sock
    try:
        sock.sendall(f'CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n'.encode('ascii'))
        response = b''
        while b'\r\n\r\n' not in response and len(response) < 65536:
            chunk = sock.recv(4096)
            if not chunk:
                break
            response += chunk
        status = response.split(b'\r\n', 1)[0].split(b' ')
        if len(status) < 2 or status[1] != b'200':
            raise OSError(tr('El proxy no abrió el túnel hacia {p1}: {p2}', p1=f'{host}:{port}',
                             p2=response.split(b'\r\n', 1)[0].decode('latin-1') or tr('sin respuesta')))
    except BaseException:
        sock.close()
        raise
    return sock


def handshake(root, host, port, context, timeout):
    with connect(root, host, port, timeout) as sock:
        with context.wrap_socket(sock, server_hostname=host) as tls:
            return [Certificate(der) for der in tls.get_unverified_chain()]


def describe(chain, run=subprocess.run):
    """Completa sujeto, emisor, caducidad y autofirma con .NET; sin datos si falla."""
    if not chain:
        return chain
    from .network import powershell_json
    import base64
    items = ','.join("'" + base64.b64encode(c.der).decode('ascii') + "'" for c in chain)
    script = ('$ErrorActionPreference = "Stop"; @(' + items + ') | ForEach-Object { '
              '$c = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new([Convert]::FromBase64String($_)); '
              '[pscustomobject]@{ subject = $c.Subject; issuer = $c.Issuer; '
              'expires = $c.NotAfter.ToString("yyyy-MM-dd"); '
              'self = [Convert]::ToBase64String($c.SubjectName.RawData) -eq [Convert]::ToBase64String($c.IssuerName.RawData) } '
              '} | ConvertTo-Json -Compress')
    data = powershell_json(script, run)
    if isinstance(data, dict):
        data = [data]
    if isinstance(data, list) and len(data) == len(chain):
        for certificate, item in zip(chain, data):
            if isinstance(item, dict):
                certificate.subject = str(item.get('subject') or '')
                certificate.issuer = str(item.get('issuer') or '')
                certificate.expires = str(item.get('expires') or '')
                certificate.self_signed = item.get('self') is True
    return chain


def check(root, url, timeout=10, run=subprocess.run):
    """Comprueba url contra el almacén de Windows por la ruta de red de MITO."""
    parsed = urllib.parse.urlsplit(url)
    host, port = parsed.hostname, parsed.port or 443
    try:
        chain = handshake(root, host, port, ssl.create_default_context(), timeout)
        return Result(url, 'trusted', chain=chain)
    except ssl.SSLCertVerificationError as exc:
        if exc.verify_code not in UNTRUSTED_CODES:
            return Result(url, 'error', exc.verify_message or str(exc))
        message = exc.verify_message or str(exc)
    except (OSError, ssl.SSLError, ValueError) as exc:
        return Result(url, 'error', str(exc))
    # Segunda conexión sin verificar, sólo para leer la cadena y ofrecer su raíz.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    try:
        chain = describe(handshake(root, host, port, context, timeout), run)
    except (OSError, ssl.SSLError, ValueError) as exc:
        return Result(url, 'error', str(exc))
    top = chain[-1] if chain else None
    state = 'untrusted' if top is not None and top.self_signed else 'incomplete'
    return Result(url, state, message, chain)


def installed(root):
    """{sha1: {subject, sha256, url, installed}} de las raíces que instaló MITO."""
    path = Path(root) / STATE
    try:
        data = read_json(path) if path.exists() else {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def certutil(arguments, run=subprocess.run):
    """certutil -user …; Windows muestra su propio aviso de seguridad al añadir o quitar raíces."""
    system = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'certutil.exe'
    result = run([str(system), '-user', *arguments], capture_output=True, text=True,
                 encoding='utf-8', errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode != 0:
        detail = (result.stdout or result.stderr or '').strip().splitlines()
        raise YitoError(tr('Windows no aplicó el cambio del certificado (cancelado o bloqueado por directiva): {p1}',
                           p1=detail[-1] if detail else result.returncode))


def install(root, url, certificate, run=subprocess.run):
    """Añade la raíz a Usuario actual → Raíz y la registra; sólo raíces autofirmadas."""
    if not certificate.self_signed:
        raise YitoError(tr('Sólo se instalan certificados raíz autofirmados'))
    staging = Path(root) / 'core/staging'
    staging.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=staging, suffix='.cer')
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write(certificate.der)
        certutil(['-addstore', 'Root', name], run)
    finally:
        Path(name).unlink(missing_ok=True)
    data = installed(root)
    data[certificate.sha1] = {'subject': certificate.subject, 'sha256': certificate.sha256, 'url': url,
                              'installed': datetime.now(timezone.utc).isoformat(timespec='seconds')}
    write_json(Path(root) / STATE, data)


def remove(root, sha1, run=subprocess.run):
    """Quita del almacén una raíz que instaló MITO; nunca otras."""
    data = installed(root)
    if sha1 not in data:
        raise YitoError(tr('MITO no instaló ese certificado'))
    certutil(['-delstore', 'Root', sha1], run)
    del data[sha1]
    write_json(Path(root) / STATE, data)
