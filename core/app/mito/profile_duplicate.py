"""Duplicar un profile dentro de la misma instancia.

Es una copia local, no una exportación: nada se enmascara ni se descarga, porque los
componentes ya están instalados y el home es único. Se copian:

- la definición del profile (apps, env, files, trust, setup…) tal cual, con un
  workspace propio;
- las entradas `workspace` de la tabla `files` (las que el usuario eligió como
  configuración), nunca el resto del workspace (proyectos, repositorios);
- el persist propio de los componentes seleccionados aislados (persist + shortcuts),
  que vive en home/profiles/<profile>/persist.

home y home/persist ya son comunes a todos los profiles, así que no se copian. Las
integraciones con el host (aplicaciones del host, «En host», «Abrir con»,
protocolos, accesos) no viajan, igual que al exportar. Los comandos de preparación
se copian pero no se ejecutan. Nunca se siguen junctions ni symlinks ni se pisa
nada que ya exista en el destino; si algo falla se retira lo copiado.
"""
from .i18n import tr
import json
import os
import shutil
import stat
from .storage import YitoError, identifier, inside, mutation


def copy_tree(source, target, skipped, created):
    """Copia archivos y carpetas regulares de source en target (que no existe)."""
    info = os.lstat(source)
    if bool(getattr(info, 'st_file_attributes', 0) & 0x400) or stat.S_ISLNK(info.st_mode):
        skipped.append(str(source))
        return
    if stat.S_ISREG(info.st_mode):
        shutil.copy2(source, target)
        created.append(target)
        return
    if not stat.S_ISDIR(info.st_mode):
        skipped.append(str(source))
        return
    target.mkdir()
    created.append(target)
    with os.scandir(source) as items:
        names = sorted(item.name for item in items)
    for name in names:
        copy_tree(source / name, target / name, skipped, created)


def plan(engine, source, name):
    """[(etiqueta, origen, destino)] que se copiarían, sin tocar nada."""
    from .isolation import isolated, persist_root
    from .profile_files import base_of, crosses_link, entries, join, label
    data = engine.profile(source)
    locks = engine.selected(data)
    workspace = inside(engine.root / 'workspaces', identifier(name))
    items = []
    for entry in entries(data.get('files', [])):
        if entry['root'] != 'workspace':
            continue
        base = base_of(engine, source, data, locks, entry)
        if crosses_link(base, entry['path']):
            raise YitoError(tr('La entrada {p1} atraviesa un enlace; no se admite', p1=(label(entry))))
        items.append((label(entry), join(base, entry['path']), join(workspace, entry['path'])))
    for lock in locks.values():
        if isolated(lock):
            items.append((f'persist · {lock["key"]}', persist_root(engine.root, lock, source),
                          persist_root(engine.root, lock, name)))
    return items


def duplicate_profile(engine, source, name, log=print):
    source, name = identifier(source), identifier(name)
    with mutation(engine.root):
        if name in engine.profiles():
            raise YitoError(tr('El profile {p1} ya existe', p1=(name)))
        data = engine.profile(source)
        items = plan(engine, source, name)
        engine.initialize()
        (engine.root / 'workspaces' / name).mkdir(exist_ok=True)
        created, skipped = [], []
        try:
            for title, origin, target in items:
                if not os.path.lexists(origin):
                    continue
                if os.path.lexists(target):
                    log(tr('Se conserva {p1}: ya existe en el destino', p1=(target)))
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    copy_tree(origin, target, skipped, created)
                except OSError as exc:
                    raise YitoError(tr('No se pudo copiar {p1}: {p2}. Cierra las aplicaciones del profile y reintenta.',
                                       p1=(title), p2=(exc))) from exc
                log(tr('Copiado: {p1}', p1=(title)))
            # Misma definición (también campos futuros), con su propio workspace.
            copy = dict(json.loads(json.dumps(data)), workspace=name)
            engine.save_profile(name, copy)
        except BaseException:
            for path in reversed(created):
                try:
                    path.rmdir() if path.is_dir() else path.unlink()
                except OSError:
                    pass
            raise
        for path in skipped:
            log(tr('Enlace omitido: {p1}', p1=(path)))
        from .terminal import prepare
        prepare(engine)
    log(tr('Profile {p1} duplicado como {p2}', p1=(source), p2=(name)))
    if data.get('setup'):
        log(tr('Comandos de preparación sin ejecutar. Puedes lanzarlos desde Configuración del profile → Preparación.'))
    return name
