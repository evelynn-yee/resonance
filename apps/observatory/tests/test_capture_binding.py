"""Synthetic linked read → optional, independently authorized capture."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from observatory import identities, learning, linked, memory_store, spaces, storage


class Binding(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = storage.Store(Path(tmp.name)/'cfg', Path(tmp.name)/'db')
        self.root.start()
        self.sid = spaces.create(self.root, 'kite')['id']
        self.store = spaces.lookup(self.root, self.sid)
        with self.store.connection() as db:
            for name in ['fern', 'elm']:
                spaces.identify(db, spaces.Identity(subject=name, label=name, previous=0))
        sender = dict(harness='openclaw', instance='stage', kind='human', external_id='profile')
        self.pair = dict(observer=dict(sender, kind='agent', external_id='writer'), sender=sender)
        for key, subject in [('observer', 'kite'), ('sender', 'fern')]:
            self.link(key, subject)
        self.reader = linked.LinkedReader(self.root, 'stage', 'a'*64, unified=True)
        self.writer = learning.Capture(self.root, 'stage', 'b'*64, [self.sid], 'synthetic')
        self.data = dict(self.pair, text='Paper birds.', event='c'*64)

    def link(self, key, subject):
        identities.link(self.root, self.sid, identities.Link(account=self.pair[key], subject=subject))

    def unlink(self, key):
        row = next(r for r in identities.listing(self.root, self.sid) if r['account'] == self.pair[key])
        identities.unlink(self.root, self.sid, identities.Unlink(subject=row['subject'], id=row['id']))

    def sql(self, statement):
        with self.store.connection() as db:
            return [tuple(row) for row in db.execute(statement)]

    def read(self, **changes):
        return self.reader.project(dict(self.pair, cue='Paper birds.') | changes)

    def enable(self):
        self.sql('UPDATE notebook SET capture=1, generation=generation+1')
        return self.read()['binding']

    def test_opt_in_and_empty_projection(self):
        self.assertNotIn('binding', self.read())
        binding = self.enable()
        self.assertRegex(binding, '^[0-9a-f]{64}$')
        self.assertEqual(binding, self.read(cue='Another topic')['binding'])
        self.assertIsNone(self.reader.project(self.pair))  # No cue-less route to a binding.
        peer = dict(self.pair['sender'], kind='agent', external_id='peer')
        identities.link(self.root, self.sid, identities.Link(account=peer, subject='elm'))
        self.assertNotIn('binding', self.read(sender=peer))
        self.assertNotIn('binding', self.read(sender=dict(peer, external_id='unknown')))
        self.assertIsNone(self.writer.project(self.data))
        for bad in [None, binding + 'a', 'z'*64, '0'*64]:
            self.assertIsNone(self.writer.project(dict(self.data, binding=bad)))
        self.assertFalse(self.sql('SELECT * FROM experiences'))
        self.assertEqual(self.writer.project(dict(self.data, binding=binding)), {'accepted': True})

    def test_relink_either_endpoint_even_to_the_same_subject(self):
        binding = self.enable()
        for key, subject in [('observer', 'kite'), ('sender', 'fern'), ('sender', 'elm')]:
            self.unlink(key)
            self.assertNotIn('binding', self.read())
            self.assertIsNone(self.writer.project(dict(self.data, binding=binding)))
            self.link(key, subject)
            new = self.read()['binding']
            self.assertNotEqual(binding, new)
            self.assertIsNone(self.writer.project(dict(self.data, binding=binding)))
            binding = new
        self.assertFalse(self.sql('SELECT * FROM experiences'))
        self.assertEqual(self.writer.project(dict(self.data, binding=binding)), {'accepted': True})
        self.assertEqual(self.sql('SELECT subject FROM experiences'), [('elm',)])

    def test_policy_and_pause(self):
        binding = self.enable()
        for change in ["UPDATE runtime SET paused='operator'", 'UPDATE notebook SET capture=0']:
            self.sql(change)
            self.assertNotIn('binding', self.read())
            self.assertIsNone(self.writer.project(dict(self.data, binding=binding)))
            self.sql('UPDATE runtime SET paused=NULL')
        replacement = self.enable()
        self.assertNotEqual(binding, replacement)
        self.assertIsNone(self.writer.project(dict(self.data, binding=binding)))
        self.assertFalse(self.sql('SELECT * FROM experiences'))

    def test_recall_off_no_search_or_binding_even_with_a_stale_capture_flag(self):
        binding = self.enable()
        self.sql('UPDATE notebook SET recall=0')
        self.reader.semantic = Mock()
        with patch('observatory.recall.project') as project:
            result = self.read()
            project.assert_not_called()
        self.reader.semantic.query.assert_not_called()
        self.assertEqual([result[k] for k in ['cards','memories','mentions']], [None, [], []])
        self.assertNotIn('binding', result)
        self.assertIsNone(self.writer.project(dict(self.data, binding=binding)))

    def test_wrappers_never_reach_search_or_queue(self):
        binding = self.enable()
        self.reader.semantic = Mock()
        for text in ['Replied message (untrusted, for context):\n{}\nHello', 'Observatory · echo', 'Conversation info: ⟦openclaw:ctx⟧',
                     'OpenClaw runtime context:\nmetadata', 'x\n[[OPENCLAW_INTERNAL_CONTEXT_BEGIN]]']:
            self.assertIsNone(self.read(cue=text))
            self.assertIsNone(self.read(mentionCue=text))
            self.assertIsNone(self.writer.project(dict(self.data, binding=binding, text=text)))
        self.reader.semantic.query.assert_not_called()
        self.assertFalse(self.sql('SELECT * FROM experiences'))

    def test_during_embedding_recheck_links_and_policy(self):
        self.enable()
        def replace(*_):
            self.unlink('observer')
            self.link('observer', 'kite')
        self.reader.semantic = Mock()
        self.reader.semantic.query.side_effect = replace
        self.assertIsNone(self.read())
        self.reader.semantic.query.side_effect = lambda *_: self.sql('UPDATE notebook SET recall=0')
        self.assertIsNone(self.read())

    def test_registry_lock_held_through_local_generation_recheck(self):
        binding = self.enable()
        enqueue = memory_store.enqueue
        def change(store, **kwargs):
            with self.root.connection() as db:
                db.execute('PRAGMA busy_timeout=0')
                with self.assertRaisesRegex(sqlite3.OperationalError, 'locked'):
                    db.execute('BEGIN IMMEDIATE')
            self.sql('UPDATE notebook SET generation=generation+1')
            return enqueue(store, **kwargs)
        with patch.object(memory_store, 'enqueue', side_effect=change):
            self.assertEqual(self.writer.project(dict(self.data, binding=binding)), {'accepted': False})
        self.assertFalse(self.sql('SELECT * FROM experiences'))
