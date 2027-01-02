"""Operator-only cold maintenance. No services, Store.start(), or in-place writes."""
import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from . import spaces
from .storage import SCHEMA_VERSION, Store
from .verify import verify

FORMAT = 'observatory-cold-v1'
BUILD = re.compile(r'(?:[a-f0-9]{40}|(?:sha256:)?[a-f0-9]{64})')
SPACE = r'(?:spaces/[a-f0-9]{32}/)?'
FOLDER = re.compile(r'(?:config|data)/(?:spaces|spaces/[a-f0-9]{32})')
FILE = re.compile(r'data/' + SPACE + r'(?:observatory\.db|learning\.lock)')


def inspect_copy(root):
    verify(root)
    return [root, *(spaces.lookup(root, row['id']) for row in spaces.registry(root))]


def _reset_capture(store):
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        # An increment could replay a binding minted after the old snapshot.
        # Choose a fresh generation in the range of exact browser integers.
        previous = db.execute('SELECT generation FROM notebook').fetchone()[0]
        generation = secrets.randbelow(2**52) + 1
        if generation == previous:
            generation += 1
        db.execute('UPDATE notebook SET capture=0,episodes=0,dream_request=NULL,generation=?', (generation,))


def _directory(path):
    path = Path(path).absolute()
    if '..' in path.parts or path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError('Expected a real directory without symlinks')
    return path


def _separate(*paths):
    for index, path in enumerate(paths):
        for other in paths[:index]:
            if path == other or path in other.parents or other in path.parents:
                raise ValueError('Mounts and destination must be separate')


def _regular(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('Not a private regular file')


def _digest(path):
    _regular(path)
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def _inventory(mounts, destination=None):
    # Traverse the actual trees, never any name supplied by a manifest. Refuse
    # SQLite sidecars rather than ignoring a WAL or recovering on the original.
    entries = {}

    def walk(folder, prefix):
        if destination:
            (destination / prefix).mkdir(mode=0o700)
        for path in folder.iterdir():
            name = prefix + '/' + path.name
            if stat.S_ISDIR(path.lstat().st_mode) and FOLDER.fullmatch(name):
                entries[name] = None
                walk(path, name)
            elif FILE.fullmatch(name):
                entries[name] = _digest(path)
                if destination:
                    target = destination / name
                    with path.open('rb') as src, target.open('xb') as dst:
                        os.fchmod(dst.fileno(), 0o600)
                        shutil.copyfileobj(src, dst)
            else:
                raise ValueError('Unexpected mount entry or SQLite sidecar')

    for key, folder in mounts.items():
        walk(folder, key)
    return entries


def _mounts(folder):
    return {key: _directory(folder / key) for key in ('config', 'data')}


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate manifest key')
    return result


def _manifest(folder, build):
    if {p.name for p in folder.iterdir()} != {'config', 'data', 'manifest.json'}:
        raise ValueError('Invalid backup layout')
    path = folder / 'manifest.json'
    _regular(path)
    record = json.loads(path.read_bytes(), object_pairs_hook=_unique)
    if (not isinstance(record, dict) or set(record) != {'format', 'created_utc', 'build', 'schema', 'files'}
            or record['format'] != FORMAT or record['build'] != build
            or type(record['schema']) is not int or record['schema'] != SCHEMA_VERSION
            or not isinstance(record['files'], dict)):
        raise ValueError('Unknown backup format, schema or mismatched build')
    datetime.strptime(record['created_utc'], '%Y-%m-%dT%H:%M:%SZ')
    return record


def _write_record(path, record):
    with path.open('x', encoding='utf-8') as f:
        os.fchmod(f.fileno(), 0o600)
        json.dump(record, f, sort_keys=True, indent=2)
        f.write('\n')


def _sync(folder):
    for path in folder.iterdir():
        if path.is_dir():
            _sync(path)
        else:
            with path.open('rb') as f:
                os.fsync(f.fileno())
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def _stage(inputs, output, scratch):
    if output is None:
        parent = _directory(scratch)
        if any(parent == p or p in parent.parents for p in inputs):
            raise ValueError('Scratch must be outside the backup')
    else:
        output = Path(output).absolute()
        parent = _directory(output.parent)
        _separate(*inputs, output)
        if os.path.lexists(output):
            raise FileExistsError('Choose an unused destination')
    with tempfile.TemporaryDirectory(prefix='.observatory-', dir=parent) as tmp:
        stage = Path(tmp)
        yield stage
        if output is not None:
            _sync(stage)
            if os.path.lexists(output):
                raise FileExistsError('Destination changed')
            stage.rename(output)


def run(args):
    if not args.stopped or not BUILD.fullmatch(args.build):
        raise ValueError('Confirm shutdown and supply a pinned build')
    action = args.action
    if action == 'backup':
        mounts = {'config': _directory(args.config), 'data': _directory(args.data)}
        inputs = tuple(mounts.values())
        _separate(*inputs)
        manifest = None
    else:
        backup = _directory(args.backup)
        inputs = (backup,)
        manifest = _manifest(backup, args.build)
        mounts = _mounts(backup)
    output = None if action == 'validate' else args.output
    scratch = (args.scratch or backup.parent) if action == 'validate' else None
    with _stage(inputs, output, scratch) as stage:
        files = _inventory(mounts, stage)
        if manifest and manifest['files'] != files:
            raise ValueError('Backup inventory or checksums changed')
        copied = _mounts(stage)
        if _inventory(copied) != files:
            raise ValueError('Incomplete copy')
        root = Store(copied['config'], copied['data'])
        stores = inspect_copy(root)
        if _inventory(copied) != files:
            raise ValueError('Verification changed the snapshot')
        now = datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
        result = dict(action=action, schema=SCHEMA_VERSION, build=args.build, spaces=len(stores)-1)
        if action == 'backup':
            manifest = dict(format=FORMAT, created_utc=now, schema=SCHEMA_VERSION, build=args.build, files=files)
            _write_record(stage / 'manifest.json', manifest)
            if _manifest(stage, args.build) != manifest:
                raise ValueError('Invalid written manifest')
        result['manifest_sha256'] = _digest((stage if action == 'backup' else backup) / 'manifest.json')
        if action == 'restore':
            for store in stores:
                _reset_capture(store)
            verify(root)
            result.update(source_schema=SCHEMA_VERSION, source_build=args.build, capture=False, created_utc=now)
            _write_record(stage / 'maintenance.json', result)
        if _inventory(mounts) != files or (action != 'backup' and _manifest(backup, args.build) != manifest):
            raise ValueError('Source changed during maintenance')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for name in ('backup', 'validate', 'restore'):
        cmd = commands.add_parser(name, allow_abbrev=False)
        cmd.add_argument('--stopped', action='store_true', required=True,
                         help='confirm all services, connectors and writers are stopped')
        cmd.add_argument('--build', required=True, help='source Git commit or sha256:… image digest')
        if name == 'backup':
            cmd.add_argument('--config', type=Path, required=True)
            cmd.add_argument('--data', type=Path, required=True)
        else:
            cmd.add_argument('--backup', type=Path, required=True)
        if name == 'validate':
            cmd.add_argument('--scratch', type=Path, help='private scratch parent (default: beside backup)')
        else:
            cmd.add_argument('--output', type=Path, required=True, help='new directory under a private parent')
    args = parser.parse_args(argv)
    try:
        result = run(args)
    except Exception:
        # Validation exceptions may contain paths or private text.
        parser.exit(1, 'Maintenance failed. Check offline state, paths, capacity, build, schema and integrity.\n')
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
