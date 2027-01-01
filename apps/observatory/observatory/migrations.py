"""Offline notebook upgrades. Only operate on private staging copies."""
import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from functools import cache

from . import compaction, llama, memory_store, spaces
from .fixtures import REVISION
from .storage import BASELINE, SCHEMA_VERSION
from .schema import FOUNDATION_SCHEMA
from .verify import verify

# Store.start() from cb9b380bac61342dabddc033095c3ea315ba1da9686d5c4835ec2a5f3c80e147.
# Include views, indexes (including implicit ones), FTS shadow tables and triggers.
PREVIOUS_DDL = 'dca80645846a000ed8c1944a9386a33d68fdff8641cc3f04cb639bffd57b7dfc'


SCHEMA_21_DDL = '00022c79fcbdc3e1445c7a408f8b78a2fc51f223f565bb9cd4393e432857558d'


def _fingerprint(db):
    rows = [tuple(row) for row in db.execute(
        'SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name')]
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


@cache
def _current_ddl():
    if SCHEMA_VERSION != 22:
        raise RuntimeError('Maintenance requires the schema 22 build')
    with closing(sqlite3.connect(':memory:')) as db:
        for sql in BASELINE:
            db.execute(sql)
        return _fingerprint(db)


def _check_schema(db, expected):
    version = db.execute('PRAGMA user_version').fetchone()[0]
    if version not in (20, 21, 22) or (expected is not None and version != expected):
        raise ValueError('Unsupported or mixed schema versions')
    if _fingerprint(db) != {20: PREVIOUS_DDL, 21: SCHEMA_21_DDL, 22: _current_ddl()}[version]:
        raise ValueError('Unexpected SQLite schema')
    if (db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok'
            or db.execute('PRAGMA foreign_key_check').fetchone()):
        raise ValueError('Broken database or foreign key')
    for table, key in (('runtime', 'id'), ('notebook', 'singleton'),
                       ('lifecycle', 'singleton'), ('reflection_clock', 'singleton')):
        if [row[0] for row in db.execute(f'SELECT {key} FROM {table}')] != [1]:
            raise ValueError('Invalid control row')
    if db.execute('''SELECT 1 FROM steward s LEFT JOIN identities i ON i.subject=s.agent
                     WHERE i.subject IS NULL UNION ALL
                     SELECT 1 FROM memories m JOIN experiences e USING(event)
                     WHERE m.subject!=e.subject OR m.perspective!=e.perspective UNION ALL
                     SELECT 1 FROM supports s JOIN memories c ON c.id=s.derived
                     JOIN memories m ON m.id=s.source WHERE c.kind!='card' OR m.kind!='interpretation'
                     OR c.subject!=m.subject OR c.perspective!=m.perspective LIMIT 1''').fetchone():
        raise ValueError('Broken notebook lineage')
    # SQLite's general integrity_check doesn't check the internal FTS index.
    db.execute("INSERT INTO recall_terms(recall_terms) VALUES('integrity-check')")
    db.rollback()
    return version


def _verify_previous(root, stores):
    """Equivalent of the schema 20 verifier, without invoking an old executable."""
    for store in stores:
        store.settings()
        with store.connection() as db:
            memory_store.verify_vectors(db)
            compaction.verify(db)
            revisions = db.execute('SELECT revision FROM activations UNION SELECT active FROM runtime '
                                   'UNION SELECT revision FROM jobs').fetchall()
        for (revision,) in revisions:
            if revision is not None and revision != REVISION:
                llama.load(store, revision)
        draft = store.config / 'draft.json'
        if draft.exists():
            llama.Profile.model_validate_json(draft.read_bytes())
    with root.connection() as db:
        for child in stores[1:]:
            with child.connection() as local:
                agent = spaces.agent_id(local)
                subjects = {r[0] for r in local.execute('SELECT subject FROM identities')}
            links = db.execute('SELECT subject,is_self FROM external_links WHERE space=?', (child.data.name,))
            if any(subject not in subjects or bool(own) != (agent == subject) for subject, own in links):
                raise ValueError('Broken external identity')


def inspect_copy(root, expected=None):
    """Check every database, including the correspondence of both mount trees."""
    with root.connection() as db:
        version = _check_schema(db, expected)
    ids = {row['id'] for row in spaces.registry(root)}
    for folder in (root.config / 'spaces', root.data / 'spaces'):
        if ({p.name for p in folder.iterdir()} if folder.exists() else set()) != ids:
            raise ValueError('Unregistered or missing space')
    stores = [root]
    for sid in sorted(ids):
        child = spaces.child(root, sid)
        with child.connection() as db:
            _check_schema(db, version)
            if db.execute('SELECT 1 FROM spaces').fetchone():
                raise ValueError('Nested registry')
        stores.append(spaces.lookup(root, sid))
    for store in stores:
        for path in (store.config / 'profiles').glob('*.json'):
            llama.load(store, path.stem)
    if version == 20:
        _verify_previous(root, stores)
    else:
        verify(root, version=version)
    return version, stores


def _to_21(db):
    # Keep foreign-key targets and memory_content pointing at the original
    # names. Drop the renamed tables before restoring their indexes/triggers.
    if db.execute("SELECT 1 FROM experiences WHERE substr(event,1,8)='episode:' LIMIT 1").fetchone():
        raise ValueError('Legacy receipt uses the new reserved episode namespace')
    db.execute('ALTER TABLE experiences RENAME TO old_experiences')
    db.execute('ALTER TABLE notebook RENAME TO old_notebook')
    for sql in BASELINE:
        if sql.startswith(('CREATE TABLE experiences ', 'CREATE TABLE notebook ')):
            db.execute(sql)
    # Receipt rowids are public notebook handles and can have gaps.
    db.execute('''INSERT INTO experiences(rowid,event,subject,perspective,scope,observed,source,
                  fingerprint,replaces,state,attempts,reason) SELECT rowid,* FROM old_experiences''')
    db.execute('''INSERT INTO notebook(singleton,recall,generation,dream_request)
                  SELECT singleton,recall,generation,dream_request FROM old_notebook''')
    db.execute('DROP TABLE old_experiences')
    db.execute('DROP TABLE old_notebook')
    for sql in BASELINE:
        if sql.startswith(('CREATE TABLE exchanges ', 'CREATE INDEX exchange_thread ',
                           'CREATE INDEX episode_members ', 'CREATE TABLE episode_views ',
                           'CREATE INDEX views_by_episode ', 'CREATE TRIGGER immutable_exchange ',
                           'CREATE INDEX work_order ', 'CREATE TRIGGER immutable_receipt ')):
            db.execute(sql)
    if _fingerprint(db) != SCHEMA_21_DDL:
        raise ValueError('Migration did not reproduce schema 21')


def _upgrade(db):
    if db.execute('PRAGMA user_version').fetchone()[0] == 20:
        _to_21(db)
    for sql in FOUNDATION_SCHEMA:
        db.execute(sql)
    db.execute('PRAGMA user_version=22')
    if _fingerprint(db) != _current_ddl() or db.execute('PRAGMA foreign_key_check').fetchone():
        raise ValueError('Migration did not reproduce the target schema and references')


def prepare_copy(root, version, stores, *, upgrade):
    """Publish nothing until every registry and space has passed final validation."""
    if upgrade and version not in (20, 21):
        raise ValueError('Upgrade accepts only schema 20 or 21')
    target = SCHEMA_VERSION if upgrade else version
    for store in stores:
        with store.connection() as db:
            if upgrade:
                db.execute('PRAGMA foreign_keys=OFF')
                db.execute('PRAGMA legacy_alter_table=ON')
            db.execute('BEGIN IMMEDIATE')
            if upgrade:
                _upgrade(db)
            # Don't replay bindings minted after an old snapshot by simply
            # incrementing its counter. Stay within exact browser integers.
            previous = db.execute('SELECT generation FROM notebook').fetchone()[0]
            generation = secrets.randbelow(2**52) + 1
            if generation == previous:
                generation += 1
            episodes = ',episodes=0' if target >= 21 else ''
            db.execute(f'UPDATE notebook SET capture=0,generation=?{episodes}', (generation,))
    inspect_copy(root, target)
