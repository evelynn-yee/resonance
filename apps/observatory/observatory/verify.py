"""Verify stopped mounts, including referenced revisions. Does not run migrations."""
import json
import os
import sqlite3
from pathlib import Path
from . import compaction, episodes, llama, memory_store, spaces
from .fields import FOUNDATIONS, THEMES
from .fixtures import REVISION
from .storage import Store, SCHEMA_VERSION


def _hybrid_card(body, kind, sources):
    """Reject orphaned or crossed journal links, including in retired revisions."""
    def require(ok):
        if not ok:
            raise RuntimeError('Invalid hybrid card lineage')

    def citations(refs):
        require(isinstance(refs,list) and refs and all(type(i) is int and i in sources for i in refs)
                and len(set(refs))==len(refs))

    require(set(body)=={'fields','journal','themes','citations','inputs'})
    citations(body['inputs'])
    require(set(body['inputs'])==sources)
    notes, slots = body['journal'], body['themes']
    require(isinstance(notes,list) and isinstance(slots,dict) and len(slots)<=len(THEMES))
    require(set(slots)==set(THEMES[:len(slots)]))
    require(isinstance(body['fields'],dict) and set(body['fields'])==set(FOUNDATIONS[kind])|set(slots))
    require(isinstance(body['citations'],dict) and
            set(body['citations'])=={f for f,v in body['fields'].items() if v is not None})
    for n in notes:
        require(isinstance(n,dict) and set(n)=={'value','verdict','citations'})
        require(n['verdict'] in ('supported','reflection') and (kind!='person' or n['verdict']=='supported'))
        memory_store.check_text(n['value'])
        citations(n['citations'])
    for field, refs in body['citations'].items():
        citations(refs)
        memory_store.check_text(body['fields'][field])
    seen = set()
    for field, index in slots.items():
        if isinstance(index,list):
            require(len(index)==2)
            indices = index
        else:
            indices = [index]
        for i in indices:
            require(type(i) is int and 1<=i<=len(notes) and i not in seen)
            seen.add(i)
        parts = [notes[i-1] for i in indices]
        refs = list(dict.fromkeys(k for note in parts for k in note['citations']))
        require(body['citations'].get(field)==refs and
                body['fields'][field].endswith(': '+' '.join(note['value'] for note in parts)))


def _journals(db):
    for key, view, subject, state, raw in db.execute(
            "SELECT id,perspective,subject,state,body FROM memories WHERE kind='card'"):
        body = json.loads(raw)
        if 'journal' not in body and 'themes' not in body:
            continue
        sources = {r[0] for r in db.execute("""SELECT m.id FROM supports s JOIN memories m ON m.id=s.source
            WHERE s.derived=? AND m.kind='interpretation' AND m.subject=? AND m.perspective=?
            AND (?!='current' OR m.state='current')""", (key,subject,view,state))}
        if len(sources)!=db.execute('SELECT count(*) FROM supports WHERE derived=?',(key,)).fetchone()[0]:
            raise RuntimeError('Invalid hybrid card scope')
        _hybrid_card(body, 'soul' if view=='self' else view, sources)


def verify(store, *, root=True, version=SCHEMA_VERSION):
    store.settings()
    if root:
        for row in spaces.registry(store):
            child = spaces.lookup(store, row["id"])
            verify(child, root=False, version=version)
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
        if db.execute('PRAGMA user_version').fetchone()[0]!=version:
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
        episodes.verify(db)
        _journals(db)
        if version == 22:
            from . import foundations
            foundations.verify(db, root=root)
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
