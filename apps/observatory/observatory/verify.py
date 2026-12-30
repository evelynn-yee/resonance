"""Verify stopped mounts, including referenced revisions. Does not run migrations."""
import os
import sqlite3
from pathlib import Path
from . import compaction, llama, memory_store, spaces
from .fixtures import REVISION
from .storage import Store, SCHEMA_VERSION


def verify(store, *, root=True):
    store.settings()
    if root:
        for row in spaces.registry(store):
            child = spaces.lookup(store, row["id"])
            verify(child, root=False)
            with child.connection() as local:
                subjects = {item[0] for item in local.execute("SELECT subject FROM identities")}
            with store.connection() as db:
                links = db.execute("SELECT subject,is_self FROM external_links WHERE space=?", (row["id"],))
                for subject, own in links:
                    if subject not in subjects or bool(own) != (subject == row["agent"]):
                        raise RuntimeError("External identity does not match its space")
    if not store.db.is_file():
        raise RuntimeError("Missing database")
    with store.connection() as db:
        db.execute('BEGIN')
        if db.execute('PRAGMA user_version').fetchone()[0]!=SCHEMA_VERSION:
            raise RuntimeError("Unexpected database schema")
        if db.execute('PRAGMA integrity_check').fetchall()[0][0]!='ok':
            raise RuntimeError("SQLite integrity check failed")
        if db.execute('PRAGMA foreign_key_check').fetchall():
            raise RuntimeError("Broken foreign keys")
        try:
            memory_store.verify_vectors(db)
        except ValueError as exc:
            raise RuntimeError('Invalid memory index; reindex the affected space') from exc
        try:
            compaction.verify(db)
        except ValueError as exc:
            raise RuntimeError('Invalid archive or recall membership; check the cold backup') from exc
        revisions = set(db.execute('SELECT revision FROM activations UNION SELECT active FROM runtime '
                                   'UNION SELECT revision FROM jobs'))
    for (revision,) in revisions:
        if revision is not None and revision!=REVISION:
            llama.load(store,revision)
    draft=store.config/'draft.json'
    if draft.exists():
        llama.Profile.model_validate_json(draft.read_bytes())


if __name__=='__main__':
    try:
        verify(Store(Path(os.getenv('OBSERVATORY_CONFIG','/config')),Path(os.getenv('OBSERVATORY_DATA','/data'))))
    except (ValueError,RuntimeError,OSError,sqlite3.Error):
        raise SystemExit("Verification failed: check schema, mounts, database, memory indexes and profile files.")
    print("SQLite, memory indexes, settings and referenced revisions OK")
