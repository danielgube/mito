"""Profiles exportados que acompañan a una instancia y se ofrecen al abrir el gestor.

Quien distribuye MITO puede añadir a la carpeta `import/` de la instancia uno o más
exports (`*.mito.zip` o `*.mito.json`). El gestor los ofrece para importar con la
revisión habitual. Cada archivo se ofrece una sola vez (por nombre y SHA-256): aceptar
o rechazar lo registra en core/state/bundled-imports.json. No se ofrece si ya existe un
profile con ese nombre. Nada se importa sin confirmar.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from .storage import YitoError, identifier, read_json, write_json

FOLDER = 'import'
STATE = 'core/state/bundled-imports.json'
SUFFIXES = ('.mito.zip', '.mito.json')


def profile_name(path):
    """equipo.mito.zip → equipo; None si el nombre no es un identificador válido."""
    name = Path(path).name
    for suffix in SUFFIXES:
        if name.lower().endswith(suffix):
            try:
                return identifier(name[:-len(suffix)])
            except YitoError:
                return None
    return None


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def offered(root):
    path = Path(root) / STATE
    try:
        data = read_json(path) if path.exists() else {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def pending(engine):
    """[(archivo, nombre del profile)] aún no ofrecidos y sin profile con ese nombre."""
    folder = engine.root / FOLDER
    if not folder.is_dir():
        return []
    seen, profiles, result = offered(engine.root), set(engine.profiles()), []
    for path in sorted(folder.iterdir(), key=lambda item: item.name.lower()):
        name = profile_name(path)
        if not path.is_file() or name is None or name in profiles or name in {n for _, n in result}:
            continue
        try:
            if seen.get(path.name) == fingerprint(path):
                continue
        except OSError:
            continue
        result.append((path, name))
    return result


def mark_offered(root, paths):
    data = offered(root)
    for path in paths:
        try:
            data[Path(path).name] = fingerprint(path)
        except OSError:
            continue
    write_json(Path(root) / STATE, data)
