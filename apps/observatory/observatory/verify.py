"""Verify a stopped notebook registry, its spaces and all supporting evidence."""
import json
import os
import sqlite3
from pathlib import Path
from . import compaction, episodes, foundations, memory_store, spaces
from .fields import FOUNDATIONS, THEMES
from .policy import _unique
from .storage import Store, require_schema


def _card(body, kind, sources):
    """Reject orphaned or crossed journal links, including in retired revisions."""
    def require(ok):
        if not ok:
            raise RuntimeError('Invalid notebook card lineage')

    def citations(refs):
        require(isinstance(refs,list) and refs and all(type(i) is int and i in sources for i in refs)
                and len(set(refs))==len(refs))

    require(isinstance(body, dict) and set(body)=={'fields','journal','themes','citations','inputs'})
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
        body = json.loads(raw, object_pairs_hook=_unique)
        sources = {r[0] for r in db.execute("""SELECT m.id FROM supports s JOIN memories m ON m.id=s.source
            WHERE s.derived=? AND m.kind='interpretation' AND m.subject=? AND m.perspective=?
            AND (?!='current' OR m.state='current')""", (key,subject,view,state))}
        if len(sources)!=db.execute('SELECT count(*) FROM supports WHERE derived=?',(key,)).fetchone()[0]:
            raise RuntimeError('Invalid notebook card scope')
        _card(body, 'soul' if view=='self' else view, sources)


def _lineage(db):
    if db.execute('''SELECT 1 FROM steward s LEFT JOIN identities i ON i.subject=s.agent
                     WHERE i.subject IS NULL UNION ALL
                     SELECT 1 FROM memories m JOIN experiences e USING(event)
                     WHERE m.subject!=e.subject OR m.perspective!=e.perspective UNION ALL
                     SELECT 1 FROM supports s JOIN memories c ON c.id=s.derived
                     JOIN memories m ON m.id=s.source WHERE c.kind!='card' OR m.kind!='interpretation'
                     OR c.subject!=m.subject OR c.perspective!=m.perspective LIMIT 1''').fetchone():
        raise RuntimeError('Broken notebook lineage')


def _verify_database(store, *, root):
    if not store.db.is_file() or not store.config.is_dir():
        raise RuntimeError('Missing database or configuration directory')
    if any(not root or p.name != 'spaces' or p.is_symlink() or not p.is_dir() for p in store.config.iterdir()):
        raise RuntimeError('Unexpected configuration')
    with store.connection() as db:
        db.execute('BEGIN')
        require_schema(db)
        if not root and db.execute('SELECT 1 FROM spaces').fetchone():
            raise RuntimeError('Nested registry')
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('SQLite integrity check failed')
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise RuntimeError('Broken foreign keys')
        _lineage(db)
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
        foundations.verify(db, root=root)
        # SQLite's general integrity_check omits the internal FTS index. Use
        # its check command, then explicitly discard the checking transaction.
        db.execute("INSERT INTO recall_terms(recall_terms) VALUES('integrity-check')")
        db.rollback()


def verify(store):
    _verify_database(store, root=True)
    rows = spaces.registry(store)
    ids = {row['id'] for row in rows}
    for folder in (store.config / 'spaces', store.data / 'spaces'):
        if folder.is_symlink() or ({p.name for p in folder.iterdir()} if folder.exists() else set()) != ids:
            raise RuntimeError('Unregistered or missing space')
    for row in rows:
        child = spaces.lookup(store, row['id'])
        _verify_database(child, root=False)
        with child.connection() as local:
            subjects = {item[0] for item in local.execute('SELECT subject FROM identities')}
        with store.connection() as db:
            links = db.execute('SELECT subject,is_self FROM external_links WHERE space=?', (row['id'],))
            for subject, own in links:
                if subject not in subjects or bool(own) != (subject == row['agent']):
                    raise RuntimeError('External identity does not match its space')


if __name__=='__main__':
    try:
        verify(Store(Path(os.getenv('OBSERVATORY_CONFIG','/config')),Path(os.getenv('OBSERVATORY_DATA','/data'))))
    except (ValueError,RuntimeError,OSError,sqlite3.Error):
        raise SystemExit("Verification failed: check schema, mounts, database, memory indexes and lineage.")
    print("SQLite, memory indexes and notebook lineage OK")
