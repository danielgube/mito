"""Disk space of the MITO instance, measured on demand, and its temporary files.

The free/total space of the volume is one system call. The instance size needs
a walk, so callers run `measure` in a worker only at startup, after operations
that change files and on explicit request; nothing polls. The walk never follows
symlinks or junctions (host links, `En host`), so it counts each byte of this
instance once and never descends into data outside it. Sizes are logical file
sizes, not allocated clusters.

Temporary files are what MITO can rebuild or never needs again:

- staging: leftovers of interrupted operations and the previous program kept by
  a MITO update. `relocated-persist-*` and `host-data-*` may hold user data and
  are never listed.
- tmp: home/tmp, the TEMP of every profile.
- downloads: core/cache/downloads, payloads not yet published (a failed install
  keeps them to retry without downloading again).

Cleaning takes the mutation lock, skips staging and tmp entries touched in the
last hour (another MITO process may be using them) and removes each component's
downloads with its own lock, so a download in progress is left alone. Files in
use are skipped.
"""
import os
import shutil
import stat
import time
from pathlib import Path

REPARSE = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
KEPT_STAGING = ('relocated-persist-', 'host-data-')
MIN_AGE = 3600


def volume(root):
    usage = shutil.disk_usage(root)
    return {'total': usage.total, 'used': usage.used, 'free': usage.free}


def _linked(entry, info):
    return entry.is_symlink() or getattr(info, 'st_file_attributes', 0) & REPARSE


def tree_size(folder, cancelled=lambda: False):
    """Sum of regular file sizes below folder; links and junctions are not followed."""
    folder = Path(folder)
    try:
        info = folder.lstat()
    except OSError:
        return 0
    if stat.S_ISREG(info.st_mode):
        return info.st_size
    if folder.is_symlink() or getattr(info, 'st_file_attributes', 0) & REPARSE:
        return 0
    total, pending = 0, [str(folder)]
    while pending:
        if cancelled():
            return None
        current = pending.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if _linked(entry, info):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(entry.path)
                    elif stat.S_ISREG(info.st_mode):
                        total += info.st_size
        except OSError:
            continue
    return total


def _children(folder):
    try:
        return sorted(Path(folder).iterdir())
    except OSError:
        return []


def temporary_entries(root):
    """{kind: [paths]} that cleaning may remove."""
    root = Path(root)
    staging = [path for path in _children(root/'core/staging') if not path.name.startswith(KEPT_STAGING)]
    downloads = [app for bucket in _children(root/'core/cache/downloads') if bucket.is_dir()
                 for app in _children(bucket) if app.is_dir()]
    return {'staging': staging, 'tmp': _children(root/'home/tmp'), 'downloads': downloads}


def measure(root, cancelled=lambda: False):
    """Volume usage plus instance and temporary sizes, or None when cancelled."""
    root = Path(root)
    result = volume(root)
    temporary = {}
    for kind, paths in temporary_entries(root).items():
        temporary[kind] = 0
        for path in paths:
            size = tree_size(path, cancelled)
            if size is None:
                return None
            temporary[kind] += size
    instance = tree_size(root, cancelled)
    if instance is None:
        return None
    result.update(mito=instance, temporary=min(sum(temporary.values()), instance), temporary_kinds=temporary)
    return result


def _recent(path, now):
    try:
        return now - path.lstat().st_mtime < MIN_AGE
    except OSError:
        return True


def _unlink(path):
    try:
        path.unlink()
    except PermissionError:
        # Read-only files (Git objects, extracted payloads) need the attribute cleared.
        os.chmod(path, stat.S_IWRITE)
        path.unlink()


def _delete(path, report):
    """Delete path file by file; returns (bytes freed, something was kept).

    Links and junctions are removed as links, never followed. report(n) is called
    after each deleted file so callers can show progress.
    """
    try:
        info = path.lstat()
    except FileNotFoundError:
        return 0, False
    except OSError:
        return 0, True
    is_dir = stat.S_ISDIR(info.st_mode)
    if path.is_symlink() or getattr(info, 'st_file_attributes', 0) & REPARSE:
        try:
            os.rmdir(path) if is_dir else path.unlink()
            return 0, False
        except OSError:
            return 0, True
    if not is_dir:
        try:
            _unlink(path)
        except OSError:
            return 0, True
        report(info.st_size)
        return info.st_size, False
    freed, kept = 0, False
    try:
        children = [Path(entry.path) for entry in os.scandir(path)]
    except OSError:
        return 0, True
    for child in children:
        size, child_kept = _delete(child, report)
        freed += size
        kept = kept or child_kept
    try:
        os.rmdir(path)
    except OSError:
        kept = True
    return freed, kept


def clean(root, progress=lambda done, total: None):
    """Remove temporary files; returns (bytes freed, entries kept because in use or recent).

    progress(done, total) receives bytes deleted and bytes to delete.
    """
    from .download_cache import exclusive
    from .storage import YitoError, mutation
    root = Path(root)
    freed, kept, now = 0, 0, time.time()
    with mutation(root):
        entries = temporary_entries(root)
        loose = []
        for path in entries['staging'] + entries['tmp']:
            if _recent(path, now):
                kept += 1
            else:
                loose.append(path)
        total = sum(tree_size(path) for path in loose + entries['downloads'])
        done = 0
        progress(0, total)

        def report(size):
            nonlocal done
            done += size
            progress(min(done, total), total)

        for path in loose:
            size, entry_kept = _delete(path, report)
            freed, kept = freed + size, kept + entry_kept
        for path in entries['downloads']:
            try:
                # The component's download lock: one in progress is left alone.
                with exclusive(root, f'{path.parent.name}/{path.name}', wait=False):
                    size, entry_kept = _delete(path, report)
            except YitoError:
                kept += 1
                continue
            freed, kept = freed + size, kept + entry_kept
        progress(total, total)
    return freed, kept


def human(size):
    value = float(size)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if value < 1024 or unit == 'TB':
            return f'{value:.0f} {unit}' if unit == 'B' or value >= 100 else f'{value:.1f} {unit}'
        value /= 1024


def bar(usage, width=20):
    """Segments: MITO temporary files, rest of MITO, other volume data, free space."""
    total = max(usage['total'], 1)
    temporary = usage.get('temporary') or 0
    mito = usage.get('mito') or 0
    used = max(usage['used'], mito)
    cells = [round(width*temporary/total), round(width*mito/total), round(width*used/total)]
    # A non-empty share stays visible with at least one cell.
    if temporary and not cells[0]:
        cells[0] = 1
    if mito > temporary and cells[1] <= cells[0]:
        cells[1] = cells[0] + 1
    cells[1] = max(cells[1], cells[0])
    cells[2] = min(max(cells[2], cells[1]), width)
    cells[1] = min(cells[1], cells[2])
    cells[0] = min(cells[0], cells[1])
    return [cells[0], cells[1]-cells[0], cells[2]-cells[1], width-cells[2]]
