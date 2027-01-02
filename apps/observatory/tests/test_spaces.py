"""Owner directory isolation and strict notebook schema checks."""
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from observatory import linked, main, spaces, storage
from observatory.verify import verify


class Cutover(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.root = self.store('owner')

    def store(self, name):
        return storage.Store(self.path / name / 'config', self.path / name / 'data')

    def test_refuse_existing_data_without_mutating_records(self):
        for v in range(24):
            with self.subTest(version=v):
                root = self.store(str(v))
                root.data.mkdir(parents=True)
                with sqlite3.connect(root.db) as db:
                    db.execute(f'PRAGMA user_version={v}')
                    db.execute('CREATE TABLE before(value)')
                    db.execute('INSERT INTO before VALUES(42)')
                db.close()
                with self.assertRaisesRegex(RuntimeError,'fresh'):
                    root.start()
                with root.connection() as db:
                    self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],v)
                    self.assertEqual(db.execute('SELECT value FROM before').fetchone()[0],42)
                    self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='memories'").fetchone())

    def test_fresh_directory_and_retired_endpoints(self):
        root = self.root
        with patch.dict('os.environ', OBSERVATORY_PASSWORD='test-only-directory'):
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
                self.assertFalse({'library','synthesis_jobs','understandings','compact_groups'} & tables)
                self.assertFalse(any(t.startswith('archive_') for t in tables))
                self.assertEqual({r[1] for r in db.execute('PRAGMA table_info(identities)')},
                                 {'label','aliases','subject','version'})
                self.assertFalse({'checks', 'jobs', 'pending_samples', 'attempts', 'records', 'reviews',
                                  'links', 'activations', 'resolutions'} & tables)
                self.assertEqual({'id', 'paused'}, {r[1] for r in db.execute('PRAGMA table_info(runtime)')})

    def test_services_refuse_mixed_versions_without_upgrading(self):
        from observatory import learning, memory_worker
        self.root.start()
        sid = spaces.create(self.root,'owl')['id']
        with spaces.lookup(self.root,sid).connection() as db:
            db.execute('PRAGMA user_version=19')
        env = dict(OBSERVATORY_CONFIG=str(self.root.config), OBSERVATORY_DATA=str(self.root.data),
                   OBSERVATORY_RECALL='unified', OBSERVATORY_INSTANCE='stage',
                   OBSERVATORY_LINK_TOKEN='a'*64, OBSERVATORY_CAPTURE_TOKEN='b'*64,
                   OBSERVATORY_CAPTURE_SPACES=sid, OBSERVATORY_CAPTURE_SCOPE='synthetic')
        with patch.dict('os.environ',env,clear=True), patch('sys.argv',['worker',sid,'inspect']):
            for start in (linked.factory,learning.factory,memory_worker.main):
                with self.assertRaisesRegex(RuntimeError,'fresh'):
                    start()
            with spaces.lookup(self.root,sid).connection() as db:
                self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],19)

    def test_legacy_files_cannot_seed_a_new_store(self):
        self.root.config.mkdir(parents=True)
        for name in ('settings.json', 'draft.json', 'profiles'):
            path = self.root.config / name
            path.write_text('CANARY')
            with self.assertRaisesRegex(RuntimeError, 'fresh'):
                self.root.start()
            self.assertFalse(self.root.db.exists())
            self.assertEqual(path.read_text(), 'CANARY')
            path.unlink()

    def test_space_database_cannot_be_a_link(self):
        self.root.start()
        sid = spaces.create(self.root, 'owl')['id']
        child = spaces.lookup(self.root, sid)
        original = child.db.rename(child.data / 'original')
        child.db.symlink_to(original)
        with self.assertRaisesRegex(RuntimeError, 'private database'):
            spaces.lookup(self.root, sid)
        child.db.unlink()
        child.db.hardlink_to(original)
        with self.assertRaisesRegex(RuntimeError, 'private database'):
            spaces.lookup(self.root, sid)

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
