"""Exercise the actual local reader with invented cards and a loopback provider."""
import os
import secrets
from observatory import identity_reader, linked, spaces

UNIFIED = os.environ.get('TEST_UNIFIED') == '1'
CARDS = UNIFIED or os.environ.get('TEST_CARDS') == '1'
LINKED = CARDS or os.environ.get('TEST_LINKED') == '1'
MODE = 'unified' if UNIFIED else 'cards' if CARDS else 'linked' if LINKED else 'synthetic-identity'


def serve(grant):
    return linked.reader(grant) if LINKED else identity_reader.reader(grant)


class ProbeReader(linked.LinkedReader):
    def __init__(self, root):
        super().__init__(root, 'studio', secrets.token_hex(32), cards=CARDS and not UNIFIED, unified=UNIFIED)
        self.results = []

    def project(self, query):
        result = super().project(query)
        self.results.append((query, result))
        return result


def insert(root, sid, partner):
    store = spaces.lookup(root, sid)
    with store.connection() as db:
        key = db.execute("SELECT id FROM library WHERE kind='person' AND subject=?", (partner,)).fetchone()[0]
    if CARDS:
        with store.connection() as db:
            tag = 'amber' if spaces.agent_id(db) == 'local-rook' else 'indigo'
            ids = {k: i for k, i in db.execute('SELECT kind,id FROM library')}
        if UNIFIED:
            from observatory import memory_store as ms
            ms.enqueue(store,event='story',subject=partner,text='never-leak',origin='user',scope='synthetic',authorized=True)
            with store.connection() as db:
                db.execute("UPDATE experiences SET state='kept'")
                ms.add(db,partner,'person','interpretation',tag+' paper cranes',
                       ms.Vector('fixture','fixture',(1.,0.)),event='story')
        for kind, field, value in [('soul', 'values', 'candor'), ('person', 'interests', 'terrariums'),
                                   ('relationship', 'trust', 'mutual candor is possible'),
                                   ('soul', 'history', 'never-leak'), ('person', 'context', 'never-leak')]:
            item = spaces.Memory(scope='synthetic', field=field, experienced='2004-01-01',
                                 text=f'{tag} {value}', review=field == 'context')
            state = spaces.remember(store, ids[kind], item)['state']
            assert state == ('pending' if field == 'context' else 'accepted')
        return
    item = spaces.Memory(scope='synthetic', field='interests', experienced='2004-01-01', text='paper lapwing')
    result = spaces.remember(store, key, item)
    assert result['state'] == 'accepted'
