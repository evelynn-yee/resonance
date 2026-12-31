"""Cold-only CLI rehearsals with private, invented mount trees."""
import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from observatory import episodes, llama, maintenance, spaces, storage
from observatory.processor import Processor
from observatory.verify import verify

BUILD = 'sha256:' + 'a' * 64


def snapshot(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob('*') if p.is_file()}


class Fixture(unittest.TestCase):
    build = BUILD

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source, self.backup = self.base / 'source', self.base / 'backup'
        self.root = self.store(self.source)
        self.root.start()
        self.sid = spaces.create(self.root, 'kite')['id']
        self.child = spaces.lookup(self.root, self.sid)
        with self.child.connection() as db:
            spaces.identify(db, spaces.Identity(subject='fern', label='Fern', previous=0))

    def store(self, path):
        return storage.Store(path / 'config', path / 'data')

    def cli(self, action, *, bad=False, output=None, build=None, extra=()):
        args = [action, '--stopped', '--build', build or self.build]
        if action == 'backup':
            args += ['--config', str(self.root.config), '--data', str(self.root.data)]
        else:
            args += ['--backup', str(self.backup)]
        if action != 'validate':
            args += ['--output', str(output or self.base / action)]
        if action == 'upgrade':
            args += ['--target-build', BUILD]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            if bad:
                with self.assertRaises(SystemExit) as failure:
                    maintenance.main(args + list(extra))
                self.assertEqual(failure.exception.code, 1)
                self.assertNotIn(str(self.base), err.getvalue())
                self.assertNotIn('CANARY', err.getvalue())
                self.assertFalse(out.getvalue())
            else:
                maintenance.main(args + list(extra))
                return json.loads(out.getvalue())


class Cold(Fixture):
    def test_restore_keeps_dream_zero_retirement_and_private_revision(self):
        from observatory import dreaming, foundations, learning, memory_store
        from test_memory_first import DreamScript, Map
        with self.child.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            foundations.save(db, foundations.Edit(subject='fern',kind='person',previous=0,
                             fields={'preferences':'Pears','context':'Near a lake'},themes=[]))
        self.assertTrue(memory_store.enqueue(self.child,event='change',subject='fern',text='Apples',
                                            origin='user',scope='synthetic',authorized=True))
        worker = learning.Worker(self.child,DreamScript(),Map())
        worker.step()
        self.assertEqual(dreaming.consolidate(worker),1)
        memory_store.withdraw(self.child,'change')
        self.cli('backup')
        self.cli('restore')
        with spaces.lookup(self.store(self.base / 'restore'),self.sid).connection() as db:
            state = foundations.describe(db,'fern','person')
            self.assertTrue(state['older'])
            self.assertEqual(state['retired'],{'preferences':'developed'})
            self.assertEqual(state['current'],{'context':[dict(foundation='Near a lake')]})
            self.assertEqual(state['fields']['preferences'],'Pears')

    def test_exact_copy_and_safe_restore(self):
        self.root.update(storage.Settings(instance_name='Cold marker'))
        token = self.root.run_check()
        processor = Processor(self.root)
        jobs = processor.run_examples()
        while processor.process_one():
            pass
        profile = llama.Profile(url='http://localhost:8080', model='demo')
        revision = llama.snapshot(self.root, profile)
        with self.root.connection() as db:
            db.execute('UPDATE runtime SET active=?', (revision,))
            db.execute('UPDATE notebook SET recall=0')
        with self.child.connection() as db:
            db.execute('UPDATE notebook SET capture=1,episodes=1,generation=12')
        item = SimpleNamespace(event='a'*64, binding='b'*64, thread='c'*64,
                               text='Paper bird?', reply='A crane.')
        self.assertTrue(episodes.capture(self.child, item, 'fern', 'synthetic', 12))
        before = snapshot(self.source)
        receipt = self.cli('backup')
        self.assertEqual(receipt['spaces'], 1)
        frozen = snapshot(self.backup)
        self.assertEqual(before, {k: v for k, v in frozen.items() if k != 'manifest.json'})
        self.assertEqual(receipt['manifest_sha256'], frozen['manifest.json'])
        self.assertEqual(self.cli('validate')['manifest_sha256'], frozen['manifest.json'])
        self.assertFalse(self.cli('restore')['capture'])
        dst = self.store(self.base / 'restore')
        verify(dst)
        dst.start()
        self.assertEqual(dst.settings().instance_name, 'Cold marker')
        self.assertEqual(dst.status()['recent'][0]['token'], token)
        self.assertEqual(Processor(dst).job(jobs[0])['decision'], 'KEEP')
        self.assertEqual(llama.load(dst, revision), profile)
        self.assertEqual(dst.db.stat().st_mode & 0o777, 0o600)
        with dst.connection() as db:
            self.assertEqual(db.execute('SELECT recall FROM notebook').fetchone()[0], 0)
        with spaces.lookup(dst, self.sid).connection() as db:
            row = db.execute('SELECT capture,episodes,generation FROM notebook').fetchone()
            self.assertEqual(tuple(row[:2]), (0, 0))
            self.assertNotEqual(row[2], 12)
            self.assertEqual(db.execute('SELECT reply FROM exchanges').fetchone()[0], item.reply)
        dst.run_check()
        self.assertEqual(snapshot(self.source), before)
        self.assertEqual(snapshot(self.backup), frozen)
        self.cli('restore', bad=True)  # Never overwrite an earlier restoration.
        self.assertEqual(dst.status()['checks'], 2)
        self.cli('upgrade', extra=['--target-build', 'd'*40], bad=True)

    def test_manifest_and_file_corruption(self):
        self.cli('backup')
        path = self.backup / 'manifest.json'
        raw = path.read_text()
        manifest = json.loads(raw)
        self.cli('restore', build='d'*40, bad=True)
        for change in [dict(schema=99), dict(schema=20), dict(format='observatory-cold-v2'),
                       dict(files=manifest['files'] | {'../escape': '0'*64}), dict(extra='CANARY')]:
            with self.subTest(change=list(change)):
                path.write_text(json.dumps(manifest | change))
                self.cli('validate', bad=True)
        path.write_text('{"schema":21,' + raw[1:])
        self.cli('restore', bad=True)
        path.write_text(raw)
        settings = self.backup / 'config/settings.json'
        settings.write_text('{"instance_name":"CANARY"}')
        self.cli('restore', bad=True)
        settings.unlink()
        self.cli('restore', bad=True)
        self.assertFalse((self.base / 'restore').exists())
        self.assertFalse((self.base / 'escape').exists())

    def test_reject_unsafe_inputs_and_destinations(self):
        before = snapshot(self.source)
        alias = self.base / 'alias'
        alias.symlink_to(self.source, target_is_directory=True)
        for path in (self.source, self.root.data / 'nested', alias / 'new', self.base / 'absent/out'):
            self.cli('backup', output=path, bad=True)
        self.cli('backup', extra=['--config', str(alias / 'config')], bad=True)
        self.cli('backup', extra=['--config', str(self.root.data)], bad=True)
        unsafe = self.child.config / 'draft.json'
        unsafe.symlink_to(self.root.settings_file)
        self.cli('backup', bad=True)
        unsafe.unlink()
        os.link(self.root.settings_file, unsafe)
        self.cli('backup', bad=True)
        unsafe.unlink()
        os.mkfifo(unsafe)
        self.cli('backup', bad=True)
        unsafe.unlink()
        orphan = self.root.data / 'spaces' / ('d'*32)
        orphan.mkdir()
        self.cli('backup', bad=True)
        orphan.rmdir()
        for name in ('asterkeep.db-wal', 'asterkeep.db-shm', 'asterkeep.db-journal', '.env'):
            extra = self.child.data / name
            extra.touch()
            self.cli('backup', bad=True)
            extra.unlink()
        self.assertFalse(self.backup.exists())
        self.assertEqual(snapshot(self.source), before)
        self.cli('backup')
        self.cli('validate', extra=['--scratch', str(self.backup / 'config')], bad=True)
        self.cli('restore', output=self.backup / 'restore', bad=True)
        path = self.backup / 'data/asterkeep.db'
        path.unlink()
        path.symlink_to(self.root.db)
        self.cli('restore', bad=True)
        self.assertEqual(snapshot(self.source), before)

    def test_version_spoof_missing_trigger_and_corruption(self):
        for version in (0, 19, 20, 21, 23):
            with self.child.connection() as db:
                db.execute(f'PRAGMA user_version={version}')
            self.cli('backup', bad=True)
        with self.child.connection() as db:
            db.execute('PRAGMA user_version=22')
            db.execute('DROP TRIGGER immutable_memory')
        self.cli('backup', bad=True)
        self.child.db.write_bytes(b'CANARY')
        self.cli('backup', bad=True)
        self.assertFalse(self.backup.exists())

    def test_source_changed_during_copy_or_out_of_space(self):
        def changed(*args):
            self.root.run_check()
            return original(*args)
        original = maintenance.inspect_copy
        with patch.object(maintenance, 'inspect_copy', changed):
            self.cli('backup', bad=True)
        with patch.object(maintenance.os, 'fsync', side_effect=OSError('CANARY')):
            self.cli('backup', bad=True)
        self.assertFalse(self.backup.exists())
        self.assertFalse(list(self.base.glob('.observatory-*')))
