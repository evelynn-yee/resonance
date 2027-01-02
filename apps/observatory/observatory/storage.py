"""SQLite connections and the fresh notebook schema. No in-place upgrades."""
import os
import sqlite3
import stat
import tempfile
from contextlib import closing, contextmanager
from functools import cache
from pathlib import Path

from .schema import (DIRECTORY_SCHEMA, EXTERNAL_SCHEMA, MEMORY_SCHEMA,
                     NOTEBOOK_SCHEMA, LIFECYCLE, FOUNDATION_SCHEMA)
from .search import SCHEMA as SEARCH_SCHEMA

SCHEMA_VERSION = 22
BASELINE = (
    *DIRECTORY_SCHEMA, *EXTERNAL_SCHEMA, *MEMORY_SCHEMA, *NOTEBOOK_SCHEMA,
    *LIFECYCLE, *SEARCH_SCHEMA, *FOUNDATION_SCHEMA,
)


def _catalog(db):
    # Validate views, triggers, indexes and FTS tables, not just a version number.
    return tuple(tuple(row) for row in db.execute(
        'SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name'))


@cache
def _baseline_catalog():
    with closing(sqlite3.connect(':memory:')) as db:
        for sql in BASELINE:
            db.execute(sql)
        return _catalog(db)


def require_schema(db):
    if (db.execute('PRAGMA user_version').fetchone()[0] != SCHEMA_VERSION
            or _catalog(db) != _baseline_catalog()):
        raise RuntimeError('Unsupported database schema; use fresh configuration and data directories')
    for table, key in (('runtime', 'id'), ('notebook', 'singleton'),
                       ('lifecycle', 'singleton'), ('reflection_clock', 'singleton')):
        if [row[0] for row in db.execute(f'SELECT {key} FROM {table}')] != [1]:
            raise RuntimeError('Invalid notebook control row')


class Store:
    def __init__(self, config: Path, data: Path):
        self.config, self.data = config.resolve(), data.resolve()
        self.db = self.data / 'observatory.db'

    def start(self):
        if (self.config == self.data or self.config in self.data.parents
                or self.data in self.config.parents):
            raise ValueError('Use separate, non-nested configuration and data directories')
        fresh = not os.path.lexists(self.db)
        # A missing database amid other files is not an invitation to initialize.
        if fresh and any(p.exists() and any(p.iterdir()) for p in (self.config, self.data)):
            raise RuntimeError('Missing database; use fresh configuration and data directories')
        if not fresh:
            # Do not change journal mode or create missing directories on an
            # incompatible installation, even if its version number matches.
            with self.connection() as db:
                require_schema(db)
        for folder in (self.config, self.data):
            if fresh:
                folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=folder):
                pass
        if fresh:
            self.db.touch(mode=0o600, exist_ok=False)
        with self.connection() as db:
            if db.execute('PRAGMA journal_mode=WAL').fetchone()[0] != 'wal':
                raise RuntimeError('SQLite WAL unavailable; check the local data mount')
            if fresh:
                db.execute('BEGIN IMMEDIATE')
                for statement in BASELINE:
                    db.execute(statement)
                db.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
        self.status()

    @contextmanager
    def connection(self):
        # Never recreate a missing database or follow a link into another space.
        try:
            info = self.db.lstat()
        except FileNotFoundError:
            raise sqlite3.OperationalError('Missing notebook database') from None
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise RuntimeError('Expected a private database file')
        uri = self.db.as_uri() + '?mode=rw'
        with closing(sqlite3.connect(uri, uri=True, timeout=3)) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            with db:
                yield db

    def status(self):
        if not all(d.is_dir() and os.access(d, os.W_OK | os.X_OK) for d in (self.data, self.config)):
            raise PermissionError('Check mount ownership')
        if any(p.name != 'spaces' or not p.is_dir() or p.is_symlink() for p in self.config.iterdir()):
            raise RuntimeError('Unexpected configuration; use fresh configuration and data directories')
        with self.connection() as db:
            db.execute('BEGIN')
            require_schema(db)
        return dict(schema_version=SCHEMA_VERSION)
