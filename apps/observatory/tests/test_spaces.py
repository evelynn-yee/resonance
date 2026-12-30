"""Owner directory cutover. Old records are fixtures, never notebook inputs."""
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from observatory import identities, linked, main, memory_store, schema, spaces, storage
from observatory.fixtures import REVISION
from observatory.verify import verify


def manual_history(db, agent, partner):
    """A dated report with a dependent hypothesis and index in v15–17."""
    db.execute("INSERT INTO library VALUES(1,?,?,'person')", (agent, partner))
    db.execute("""INSERT INTO jobs(id,scope,event_id,candidate_id,fingerprint,revision,created,state,origin)
                  VALUES('job','synthetic','a','b','c',?,'2000-01-01','done','user')""", (REVISION,))
    db.execute("INSERT INTO records(job_id,evidence,protected,seed) VALUES('job','paper birds',0,0)")
    db.execute("""INSERT INTO card_sources(job_id,observer,subject,grant_id,destination,experienced)
                  VALUES('job',?,?,'grant',1,'2000-01-01')""", (agent, partner))
    db.execute("""INSERT INTO readings(id,card,grant_id,started,model,state,field,value)
                  VALUES(1,1,'grant','2000-01-01','test','accepted','interests','paper birds')""")
    db.execute("""INSERT INTO changes(card,field,value,author,created,reading)
                  VALUES(1,'interests','paper birds','owner','2000-01-01',1)""")
    db.execute("""INSERT INTO understandings VALUES(1,1,'interests','context','test','2000-01-01',
                  'approved','paper birds','reason','[1]',NULL)""")
    db.execute("INSERT INTO interpretation_vectors VALUES(1,'map','1','digest',2,zeroblob(8),'2000-01-01')")
    db.execute("UPDATE runtime SET card_models='archived-profile'")
    db.execute("UPDATE identities SET reader='obsolete',expires='2099-01-01' WHERE subject=?", (partner,))


class Cutover(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.root = self.store('owner')

    def store(self, name):
        return storage.Store(self.path / name / 'config', self.path / name / 'data')

    def test_all_previous_versions(self):
        for v in range(1, storage.BASELINE_VERSION):
            with self.subTest(version=v):
                root = self.store(str(v))
                with patch.object(storage, 'MIGRATIONS', storage.MIGRATIONS[:v]):
                    root.start()
                root.start()
                verify(root)
                with root.connection() as db:
                    self.assertFalse(db.execute('SELECT * FROM memories').fetchall())
                    self.assertFalse(db.execute('SELECT * FROM experiences').fetchall())
                    self.assertFalse(db.execute('SELECT * FROM spaces').fetchall())
                    self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], len(storage.MIGRATIONS))

    def test_fresh_directory_and_retired_endpoints(self):
        root = self.root
        with patch.dict('os.environ', OBSERVATORY_PASSWORD='test-only-directory', OBSERVATORY_INGEST=''):
            app = main.create_app(root.config, root.data)
        with TestClient(app, follow_redirects=False) as client:
            client.auth = ('owner', 'test-only-directory')
            base = '/api/v1/spaces'
            self.assertEqual(client.get(base).status_code, 403)
            client.headers['X-Observatory'] = '1'
            self.assertEqual(client.post(base, json={'agent':'../path'}).status_code, 422)
            sid = client.post(base, json={'agent':'owl'}).json()['id']
            self.assertEqual(client.post(base, json={'agent':'owl'}).status_code, 409)
            local = f'{base}/{sid}'
            for path in ('/cards', '/spaces', '/static/cards.js', '/static/cards.css', '/api/v1/cards',
                         local+'/cards', local+'/cards/links', local+'/cards/identities', '/api/v1/context'):
                for method in ('GET', 'POST'):
                    expected = 405 if method == 'POST' and path.startswith('/static/') else 404
                    self.assertEqual(client.request(method, path).status_code, expected, path)
            item = dict(subject='kit',label='Kit',aliases=['Bird'],previous=0)
            directory = local+'/identities'
            self.assertEqual(client.post(directory, json=dict(item, aliases=['Blue','blue'])).status_code,422)
            self.assertEqual(client.post(directory, json=item).status_code,200)
            edit = dict(item,previous=1,label='New')
            people = client.post(directory, json=edit).json()['people']
            self.assertEqual(client.post(directory, json=edit).status_code,409)
            self.assertEqual(people, client.get(local+'/notebook').json()['people'])
            self.assertEqual(people[0], dict(subject='kit',label='New',aliases=['Bird'],version=2))
            self.assertEqual(client.get(local+'/notebook').json()['current'], {})
            del client.headers['X-Observatory']
            self.assertEqual(client.get(local+'/links').status_code,403)
            self.assertEqual(client.post(directory,json=item).status_code,403)
        for store in (root, spaces.lookup(root,sid)):
            with store.connection() as db:
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertFalse(set(schema.ARCHIVED) & tables)
                self.assertFalse(any(t.startswith('archive_') for t in tables))
                self.assertEqual({r[1] for r in db.execute('PRAGMA table_info(identities)')},
                                 {'label','aliases','subject','version'})
                self.assertNotIn('card_models', {r[1] for r in db.execute('PRAGMA table_info(runtime)')})

    def test_existing_notebook_and_links_survive_without_manual_recall(self):
        root = self.root
        agent = dict(harness='openclaw',instance='stage',kind='agent',external_id='bot')
        human = dict(agent,kind='human',external_id='contact')
        with patch.object(storage, 'MIGRATIONS', storage.MIGRATIONS[:17]):
            root.start()
            sid = spaces.create(root,'owl')['id']
            local = spaces.lookup(root,sid)
            with local.connection() as db:
                spaces.identify(db, spaces.Identity(subject='kit',label='Kit',previous=0))
                manual_history(db,'owl','kit')
                history = {t:list(map(tuple,db.execute(f'SELECT * FROM {t}'))) for t in schema.ARCHIVED}
            for subject,account in [('owl',agent),('kit',human)]:
                identities.link(root,sid,identities.Link(subject=subject,account=account))
            links = identities.listing(root,sid)
            memory_store.enqueue(local,event='pending',text='new evidence',subject='kit',scope='synthetic',
                                 authorized=True,origin='user')
        root.start()
        spaces.recover(root)
        spaces.recover(root)
        verify(root)
        self.assertEqual(links,identities.listing(root,sid))
        with local.connection() as db:
            for name, rows in history.items():
                self.assertEqual(rows,list(map(tuple,db.execute(f'SELECT * FROM archive_{name}'))))
            self.assertEqual(db.execute('SELECT card_models FROM archive_settings').fetchone()[0],'archived-profile')
            self.assertEqual(tuple(db.execute('SELECT source,state FROM experiences').fetchone()),('new evidence','pending'))
            self.assertFalse(db.execute('SELECT 1 FROM identities WHERE reader IS NOT NULL OR expires IS NOT NULL').fetchone())
            for sql in ("UPDATE identities SET reader='unexpected' WHERE subject='kit'",
                        'DELETE FROM archive_changes', 'UPDATE archive_library SET subject=subject',
                        "DELETE FROM records WHERE job_id='job'"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            spaces.identify(db,spaces.Identity(subject='kit',label='Edited',previous=1))
        reader = linked.LinkedReader(root,'stage','a'*64,unified=True)
        result = reader.project(dict(observer=agent,sender=human,cue='paper birds'))
        self.assertIsNone(result['cards'])
        self.assertEqual(result['memories'],[])
        self.assertEqual(result['mentions'],[])
        self.assertNotIn('binding',result)

    def test_services_refuse_mixed_versions_without_upgrading(self):
        from observatory import learning, memory_worker
        with patch.object(storage, 'MIGRATIONS', storage.MIGRATIONS[:17]):
            self.root.start()
            sid = spaces.create(self.root,'owl')['id']
        env = dict(OBSERVATORY_CONFIG=str(self.root.config), OBSERVATORY_DATA=str(self.root.data),
                   OBSERVATORY_RECALL='unified', OBSERVATORY_INSTANCE='stage',
                   OBSERVATORY_LINK_TOKEN='a'*64, OBSERVATORY_CAPTURE_TOKEN='b'*64,
                   OBSERVATORY_CAPTURE_SPACES=sid, OBSERVATORY_CAPTURE_SCOPE='synthetic')
        with patch.dict('os.environ',env,clear=True), patch('sys.argv',['worker',sid,'inspect']):
            for upgrade_root in (False,True):
                if upgrade_root:
                    self.root.start()
                for start in (linked.factory,learning.factory,memory_worker.main):
                    with self.assertRaisesRegex(RuntimeError,'owner migration'):
                        start()
            with spaces.lookup(self.root,sid).connection() as db:
                self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],17)
            spaces.recover(self.root)
            self.assertTrue(linked.factory())
            self.assertTrue(learning.factory())

    def test_failed_cutover_rolls_back_per_database(self):
        with patch.object(storage,'MIGRATIONS',storage.MIGRATIONS[:17]):
            self.root.start()
        with self.root.connection() as db:
            db.execute("INSERT INTO library VALUES(1,'owl','kit','person')")
            db.execute('CREATE TABLE archive_changes(blocker INTEGER)')
        with self.assertRaises(sqlite3.OperationalError):
            self.root.start()
        with self.root.connection() as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],17)
            self.assertEqual(db.execute('SELECT subject FROM library').fetchone()[0],'kit')
            self.assertTrue(db.execute("SELECT 1 FROM sqlite_master WHERE name='local_card'").fetchone())

    def test_restore_and_missing_or_swapped_store(self):
        self.root.start()
        sid = spaces.create(self.root,'owl')['id']
        restored = self.store('copy')
        shutil.copytree(self.root.config,restored.config)
        shutil.copytree(self.root.data,restored.data)
        verify(restored)
        spaces.recover(restored)
        copy = spaces.lookup(restored,sid)
        with copy.connection() as db:
            db.execute("UPDATE steward SET agent='swapped'")
        with self.assertRaises(RuntimeError):
            verify(restored)
        copy.db.rename(copy.data/'missing.db')
        with self.assertRaises(sqlite3.Error):
            spaces.recover(restored)
        self.assertFalse(copy.db.exists())
