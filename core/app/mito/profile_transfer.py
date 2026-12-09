"""Share catalog selections and chosen configuration files; never serialize profiles.

El archivo compartido contiene los componentes activos (bucket/app), para los
retenidos la versión elegida, las variables `env` del profile y, si la tabla
`files` tiene entradas, esos archivos de configuración tal cual (ZIP). Nada más:
ni integraciones con el host (aplicaciones del host, enlaces «En host», «Abrir
con»), que dependen de la máquina y de la instancia de origen. Sin archivos, el
formato sigue siendo JSON.

Variables: las de nombre sensible (misma heurística que Sanitizar) viajan como XXX
y la ruta de esta instancia se escribe como %MITO_ROOT%, que el motor expande en
cada entorno; así el profile funciona en otra instancia.
"""
from .i18n import tr
import json
import os
import re
from pathlib import Path
import zipfile
from .profile_files import component_key
from .storage import YitoError, identifier, mutation, read_json


def shareable_env(engine, env):
    """Copia exportable de env: credenciales como XXX y la raíz como %MITO_ROOT%."""
    from .profile_files import MASK, placeholder, sensitive
    root = re.compile(re.escape(str(engine.root)), re.I)
    result = {}
    for key, value in env.items():
        if sensitive(key) and not placeholder(value):
            result[key] = MASK
        else:
            result[key] = root.sub(lambda _: '%MITO_ROOT%', value)
    return result


def env_review(env):
    """[(nombre, valor, estado)] para revisar una importación: 'secret' si llega como
    XXX, 'local' si contiene una ruta absoluta fuera de MITO, '' en otro caso."""
    from .profile_files import MASK
    absolute = re.compile(r'(?<![\w%])[A-Za-z]:[\\/]|\\\\[^\\]')
    review = []
    for key, value in env.items():
        state = 'secret' if value == MASK else 'local' if absolute.search(value) else ''
        review.append((key, value, state))
    return review


def export_profile(engine, profile, destination, log=print, include=(), overwrite=False):
    """include: instalaciones (ID o bucket/app) desactivadas en el profile que también
    viajan, en `inactive`: el destinatario las instala sin activarlas.

    Sin overwrite nunca se pisa un archivo existente. Con overwrite se escribe un
    temporal completo junto al destino y se sustituye de una vez; nunca dentro de
    profiles/ ni core/, para no reemplazar archivos de la instancia."""
    from . import profile_files
    data = engine.profile(profile)
    records = engine.selected(data)
    shared = {'apps': list(dict.fromkeys(record['key'] for record in records.values()))}
    installed = engine.installed()
    extra = {}
    for item in include:
        record = installed.get(item) or next((r for r in installed.values() if r['key'] == item), None)
        if record is None:
            raise YitoError(tr('{p1} no está instalado', p1=item))
        if record['key'] not in shared['apps']:
            extra[record['key']] = record
    if extra:
        shared['inactive'] = list(extra)
    pinned = {record['key']: str(record['pinned']['version']) for record in [*records.values(), *extra.values()]
              if isinstance(record.get('pinned'), dict) and record['pinned'].get('version')}
    if pinned:
        shared['pinned'] = pinned
    if data.get('trust'):
        shared['trust'] = list(data['trust'])
    if data.get('setup'):
        shared['setup'] = [dict(step) for step in data['setup']]
    if data['env']:
        shared['env'] = shareable_env(engine, data['env'])
        hidden = [key for key, value in shared['env'].items() if value != data['env'][key] and value == profile_files.MASK]
        if hidden:
            log(tr('Variables exportadas como XXX: {p1}', p1=', '.join(hidden)))
    destination = Path(destination).expanduser()
    if overwrite:
        resolved = destination.resolve()
        for protected in (engine.root / 'profiles', engine.root / 'core'):
            if resolved.is_relative_to(protected.resolve()):
                raise YitoError(tr('No se puede sobrescribir un archivo de la instancia: {p1}', p1=destination))
        if destination.exists() and not destination.is_file():
            raise YitoError(tr('{p1} existe y no es un archivo', p1=destination))
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Se escribe siempre en un archivo nuevo; con overwrite, un temporal que después
    # sustituye al destino, para no dejar nunca un export a medias.
    target = destination.with_name(destination.name + '.mito-tmp') if overwrite else destination
    if overwrite:
        target.unlink(missing_ok=True)
    try:
        if profile_files.entries(data.get('files', [])):
            present, members = profile_files.pack(engine, profile, data, records, log)
            profile_files.write_archive(target, {'format': 1, **shared, 'files': present}, members)
        else:
            # Never overwrite an existing file (including an instance profile).
            with target.open('x', encoding='utf-8') as stream:
                json.dump(shared, stream, ensure_ascii=False, indent=2)
                stream.write('\n')
        if overwrite:
            os.replace(target, destination)
    except BaseException:
        if overwrite:
            target.unlink(missing_ok=True)
        raise
    return destination


def validate_shared(data):
    from .versions import validate_version
    if (not isinstance(data, dict) or 'apps' not in data
            or not isinstance(data['apps'], list) or not isinstance(data.get('pinned', {}), dict)):
        raise YitoError(tr('El archivo compartido debe contener únicamente una lista apps'))
    apps = []
    for app in data['apps']:
        key = component_key(app)
        if key not in apps:
            apps.append(key)
    # Componentes que viajan instalables pero desactivados en el profile.
    if not isinstance(data.get('inactive', []), list):
        raise YitoError(tr('Cada componente debe tener formato bucket/app'))
    inactive = []
    for app in data.get('inactive', []):
        key = component_key(app)
        if key not in apps and key not in inactive:
            inactive.append(key)
    pinned = {}
    for app, version in data.get('pinned', {}).items():
        key = component_key(app)
        if (key not in apps and key not in inactive) or not isinstance(version, str):
            raise YitoError(tr('Cada componente debe tener formato bucket/app'))
        pinned[key] = validate_version(version)
    from .engine import Engine
    from .profile_setup import normalize as setup
    from .trust import normalize
    env = Engine.validate_env(data.get('env', {}))
    return {'apps': apps, 'inactive': inactive, 'pinned': pinned, 'env': dict(env),
            'trust': normalize(data.get('trust', [])), 'setup': setup(data.get('setup', []))}


def read_export(source):
    """JSON {'apps', 'pinned'} o ZIP con además 'files' y 'contents', validado."""
    source = Path(source).expanduser()
    if zipfile.is_zipfile(source):
        from .profile_files import read_archive, invalid
        manifest, contents = read_archive(source)
        shared = validate_shared(manifest)
        for entry in manifest['files']:
            if entry['root'] == 'persist' and entry['app'] not in shared['apps']:
                raise invalid(entry['app'])
        return dict(shared, files=manifest['files'], contents=contents)
    if source.stat().st_size > 1024 * 1024:
        raise YitoError(tr('El archivo de profile exportado es demasiado grande'))
    data = read_json(source)
    if not isinstance(data, dict) or not set(data) <= {'apps', 'inactive', 'pinned', 'env', 'trust', 'setup'}:
        raise YitoError(tr('El archivo compartido debe contener únicamente una lista apps'))
    return validate_shared(data)


def ensure_catalogs(engine, keys, log=print):
    """Una instancia recién extraída no tiene catálogos descargados. Si falta alguno de
    los buckets que necesita el profile, descarga todos los configurados que falten
    (también pueden hacer falta para dependencias). Los existentes no se tocan, para no
    cambiar versiones sin que el usuario actualice los catálogos."""
    sources = engine.catalog.sources()
    missing = [bucket for bucket in sources if not (engine.catalog.folder / f'{bucket}.json').exists()]
    needed = {key.split('/')[0] for key in keys}
    if not missing or not needed & set(missing):
        return []
    log(tr('Faltan catálogos en esta instalación; se descargan antes de importar.'))
    with mutation(engine.root):
        for bucket in missing:
            log(tr('Actualizando {p1}…', p1=bucket))
            log(tr('{p0}: {p2} manifiestos', p0=bucket, p2=engine.catalog.import_bucket(bucket, sources[bucket])))
    return missing


def import_profile(engine, source, name, confirm_plan, confirm_unverified=None, log=print, confirm_setup=None):
    """confirm_plan(records) sin archivos, variables, sitios ni inactivos; con
    archivos, confirm_plan(records, items) y, con variables, `trust` o `inactive`,
    confirm_plan(records, items, env, trust, inactive) con env = env_review(...),
    trust la lista de URL e inactive los bucket/app que se instalan sin activar.
    La revisión ocurre antes de descargar, así que la interfaz puede instalar ahí
    las raíces que falten. Devuelve False para cancelar, True o los destinos (str)
    que se sobrescriben.

    Los comandos `setup` se guardan siempre en el profile, pero sólo se ejecutan si
    confirm_setup(nombre, pasos) devuelve True, con el profile ya importado y sus
    componentes instalados. Sin confirm_setup no se ejecuta nada."""
    name = identifier(name)
    if name in engine.profiles():
        raise YitoError(tr('Ya existe ese profile; elige otro nombre'))
    shared = read_export(source)
    if confirm_plan is None:
        raise YitoError(tr('La importación requiere revisar y confirmar los componentes'))
    reviewed = {}

    def review(records):
        extra = ((env_review(shared['env']), shared['trust'], shared['inactive'])
                 if shared['env'] or shared['trust'] or shared['inactive'] else ())
        if not shared.get('contents'):
            return bool(confirm_plan(records, (), *extra) if extra else confirm_plan(records))
        from .profile_files import plan
        items = plan(engine, name, records, shared['contents'])
        result = confirm_plan(records, items, *extra)
        if result is None or result is False:
            return False
        reviewed['items'] = items
        reviewed['overwrite'] = set() if result is True else {str(target) for target in result}
        return True
    ensure_catalogs(engine, [*shared['apps'], *shared['inactive']], log)
    # Las versiones retenidas en el origen se reproducen y quedan retenidas aquí.
    manifests, pins = {}, {}
    if shared['pinned']:
        from .versions import resolve
        for key, version in shared['pinned'].items():
            log(tr('Consultando versiones de {p1}…', p1=key))
            manifests[key], pins[key] = resolve(engine.root, engine.catalog, key, version, log=log)
    # One dependency plan and one no-hash confirmation for the entire import.
    records = engine.install([*shared['apps'], *shared['inactive']], log=log, confirm_plan=review,
                             confirm_unverified=confirm_unverified, manifests=manifests, pins=pins)
    # Los inactivos quedan instalados pero fuera de la selección del profile. Sus
    # dependencias forman parte del mismo plan y sí quedan activas.
    inactive = set(shared['inactive'])
    active = [installation for installation, record in records.items() if record['key'] not in inactive]
    with mutation(engine.root):
        if name in engine.profiles():
            raise YitoError(tr('Ya existe ese profile; las instalaciones quedan disponibles'))
        if reviewed:
            from .profile_files import write
            write(engine, name, records, reviewed['items'], reviewed['overwrite'], log)
        (engine.root/'workspaces'/name).mkdir(parents=True, exist_ok=True)
        # Las variables llegan tal cual: XXX queda visible para que se rellene.
        data = {'workspace': name, 'apps': active, 'env': shared['env']}
        if shared.get('files'):
            data['files'] = shared['files']
        if shared['trust']:
            data['trust'] = shared['trust']
        if shared['setup']:
            data['setup'] = shared['setup']
        engine.save_profile(name, data)
        from .terminal import prepare
        prepare(engine)
    log(tr('Profile {p1} importado con {p3} componentes activos', p1=(name), p3=(len(active))))
    if shared['setup']:
        if confirm_setup is not None and confirm_setup(name, shared['setup']):
            from .profile_setup import run
            run(engine, name, log)
        else:
            log(tr('Comandos de preparación sin ejecutar. Puedes lanzarlos desde Configuración del profile → Preparación.'))
    return name
