"""Comandos de preparación de un profile (`setup`).

Cada paso es un comando de PowerShell que prepara el entorno: instalar una extensión
desde un archivo del profile, configurar una herramienta, etc. Es código de confianza
de quien creó el profile, no un sandbox. Nunca se ejecuta sin una acción explícita:
al importar se pregunta con los comandos a la vista y se puede repetir desde la
configuración del profile o con `mito profile setup`.

Se ejecutan con PowerShell sin perfil, el entorno completo del profile (el mismo que
una pestaña) y el workspace como carpeta de trabajo. Un paso que falla se informa y
se continúa con el siguiente; deben poder repetirse sin romper nada.
"""
import base64
import subprocess

from .i18n import tr
from .storage import YitoError

MAX_STEPS = 50
MAX_COMMAND = 8000

# Salida en UTF-8 y el código de salida del último programa como resultado del paso.
# Sin ErrorActionPreference=Stop: en Windows PowerShell 5.1 convertiría en error
# cualquier línea que un programa escriba en stderr (avisos, progreso).
PRELUDE = ("[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
           "$OutputEncoding = [System.Text.Encoding]::UTF8\n")
EPILOGUE = "\nif ($LASTEXITCODE) { exit $LASTEXITCODE }\n"


def normalize(value):
    """[{'name', 'command'}] validado. name es opcional: por defecto, la primera línea."""
    if value is None:
        return []
    shape = tr('setup debe ser una lista de hasta {p1} comandos con "command" y, opcionalmente, "name"', p1=MAX_STEPS)
    if not isinstance(value, list) or len(value) > MAX_STEPS:
        raise YitoError(shape)
    result = []
    for step in value:
        if not isinstance(step, dict) or not set(step) <= {'name', 'command'}:
            raise YitoError(shape)
        command, name = step.get('command'), step.get('name', '')
        if not isinstance(command, str) or not command.strip() or not isinstance(name, str):
            raise YitoError(shape)
        if '\0' in command or '\0' in name or len(command) > MAX_COMMAND or len(name) > 200:
            raise YitoError(tr('Comando de setup no válido: {p1}', p1=name or command[:60]))
        command = command.strip('\r\n')
        name = name.strip() or command.strip().splitlines()[0][:80]
        result.append({'name': name, 'command': command})
    return result


def error(log, message):
    """Los registros de la interfaz aceptan nivel; print y otros, sólo el texto."""
    try:
        log(message, 'error')
    except TypeError:
        log(message)


def encoded(command):
    return base64.b64encode((PRELUDE + command + EPILOGUE).encode('utf-16-le')).decode('ascii')


def run(engine, profile, log, steps=None):
    """Ejecuta los pasos (por defecto, los del profile). Devuelve [(nombre, código)]."""
    steps = normalize(engine.profile(profile).get('setup') if steps is None else steps)
    if not steps:
        log(tr('El profile {p1} no tiene comandos de preparación.', p1=profile))
        return []
    env, workspace = engine.execution_context(profile)
    results = []
    for index, step in enumerate(steps, 1):
        log(tr('Preparación {p1}/{p3}: {p5}', p1=index, p3=len(steps), p5=step['name']))
        try:
            completed = subprocess.run(
                ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                 '-EncodedCommand', encoded(step['command'])],
                cwd=workspace, env=env, capture_output=True, text=True, encoding='utf-8',
                errors='replace', stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            code = completed.returncode
            output = [*completed.stdout.splitlines(), *completed.stderr.splitlines()]
        except OSError as exc:
            code, output = -1, [str(exc)]
        for line in output:
            if line.strip():
                log(f'  {line}')
        if code:
            error(log, tr('El comando «{p1}» falló (código {p3}); se continúa con el siguiente.', p1=step['name'], p3=code))
        results.append((step['name'], code))
    failed = sum(1 for _, code in results if code)
    if failed:
        error(log, tr('Preparación terminada con {p1} de {p3} comandos fallidos.', p1=failed, p3=len(results)))
    else:
        log(tr('Preparación terminada: {p1} comandos ejecutados.', p1=len(results)))
    return results
