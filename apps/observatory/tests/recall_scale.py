"""Offline reader comparison. PYTHONPATH=. python -B tests/recall_scale.py

A cached synthetic query vector isolates search cost. The exact vector top four
are 1..4; only 6..9 contain the keyword. Check both rather than just timing.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import hashlib, json, math, random, sqlite3, struct, sys, time
import sqlite_vec
from observatory import identities, linked, spaces, storage, memory_store as ms

assert __debug__
SIZES = (100, 1_000, 10_000, 50_000, 100_000)
D = 1024
INSTANCE = 'm8-offline'
CUE = 'Where is the marigold?'
Q = [1/32] * D
UNIT = struct.pack('f', 1/32)
NEG = struct.pack('f', -1/32)
assert sys.byteorder == 'little' and UNIT[:3] == NEG[:3]
SIGNS = bytes([UNIT[3], NEG[3]] * 128)
MEASUREMENTS = 24
WARMUPS = 2
MODES = ('semantic','lexical')
START = time.monotonic()

def log(*args):
    print(f'{time.monotonic()-START:6.1f}s', *args, flush=True)

class Canned:
    profile = SimpleNamespace(model='synthetic-m8-d1024')
    calls = 0
    def query(self, cue, deadline):
        self.calls += 1
        assert cue == CUE
        return Q

def body(i):
    key = 'marigold' if 6 <= i <= 9 else 'bluebell'
    return f'Synthetic specimen {i:06d} in botanical collection {key}.'

def embedding(i):
    # Rows 1..4: scores 1, .875, .75, .625. Row 5: .546875 < .56.
    if i <= 5:
        negs = (0, 64, 128, 192, 232)[i-1]
        return NEG * negs + UNIT * (D-negs)
    signs = random.Random(i).randbytes(D).translate(SIGNS)
    assert signs.count(NEG[3]) >= 256  # cosine <= .5; no accidental hits
    blob = bytearray(UNIT * D)
    blob[3::4] = signs
    return bytes(blob)

def setup(base):
    root = storage.Store(base/'config',base/'data')
    root.start()
    sid = spaces.create(root, 'observer')['id']
    store = spaces.lookup(root, sid)
    with store.connection() as db:
        spaces.identify(db, spaces.Identity(subject='partner',label='Synthetic Partner',previous=0))
    pair = {}
    for role, kind, subject in [('observer','agent','observer'), ('sender','human','partner')]:
        account = dict(harness='openclaw',instance=INSTANCE,kind=kind,external_id='fixture-'+subject)
        identities.link(root, sid, identities.Link(subject=subject,account=account))
        pair[role] = account
    return root, store, pair

def grow(store, old, n, proto):
    stamp = '2025-01-01T00:00:00+00:00'
    # Bypass ingestion, not retrieval. Append in bounded transactions.
    with store.connection() as db:
        for start in range(old+1, n+1, 2000):
            ids = range(start, min(start+2000, n+1))
            db.execute('BEGIN IMMEDIATE')
            db.executemany("""INSERT INTO experiences(event,subject,perspective,scope,observed,source,fingerprint,state)
                VALUES(?,'partner','person','synthetic',?,?,?,'kept')""",
                ((f'e{i}',stamp,f'Synthetic input {i}',hashlib.sha256(str(i).encode()).hexdigest()) for i in ids))
            db.executemany("""INSERT INTO memories(id,subject,perspective,kind,event,body,created,state)
                VALUES(?,'partner','person','interpretation',?,?,?,'current')""",
                ((i,f'e{i}',body(i),stamp) for i in ids))
            db.executemany('INSERT INTO memory_vectors VALUES(?,?,?,?,?)',
                ((i,proto.model,proto.revision,D,embedding(i)) for i in ids))
            db.commit()
        assert db.execute('PRAGMA foreign_key_check').fetchone() is None
        assert db.execute('SELECT count(*) FROM experiences').fetchone()[0] == n
        assert db.execute('SELECT count(*) FROM memories').fetchone()[0] == n
        assert db.execute('SELECT count(*) FROM memory_vectors WHERE dimensions=1024 AND length(embedding)=4096').fetchone()[0] == n
        ms.verify_vectors(db)
    return store.db.stat().st_size

def quantile(a,p):
    return sorted(a)[math.ceil(len(a)*p)-1]

def summary(a):
    return dict(n=len(a),p50_ms=quantile(a,.5),p95_ms=quantile(a,.95),min_ms=min(a),max_ms=max(a),
                over300=sum(x>300 for x in a),frac_over300=sum(x>300 for x in a)/len(a))

def run(base):
    root, store, pair = setup(base)
    query = dict(pair, cue=CUE)
    model = Canned()
    proto = ms.Vector.make(model, Q)
    readers = {mode: linked.LinkedReader(root, INSTANCE, '0'*64, model if mode=='semantic' else None, unified=True) for mode in MODES}
    report = dict(python=sys.version.split()[0],sqlite=sqlite3.sqlite_version,sqlite_vec=sqlite_vec.__version__,
                  dims=D,warmups=WARMUPS,measurements=MEASUREMENTS,results=[])
    old = 0
    for n in SIZES:
        dbbytes = grow(store,old,n,proto)
        log(n,'validated, DB MiB',round(dbbytes/2**20,1))
        old = n
        seen = {m:{} for m in MODES}
        timings = {m:[] for m in MODES}
        warm = {m:[] for m in MODES}
        for r in range(-WARMUPS,MEASUREMENTS):
            for mode in MODES if r%2==0 else MODES[::-1]:
                reader = readers[mode]
                calls = model.calls
                start = time.perf_counter_ns()
                result = reader.project(query)
                duration = (time.perf_counter_ns()-start)/1e6
                assert model.calls == calls + (mode=='semantic')
                assert result and result['scope']==pair and result['cards'] is None and result['mentions']==[], result
                key=','.join(str(int(v['value'].split('specimen ')[1].split()[0])) for v in result['memories'])
                seen[mode][key]=seen[mode].get(key,0)+1
                (warm if r<0 else timings)[mode].append(duration)
            if r == -1:
                log(n,'warmup ms',warm)

        log(n,seen)
        stage = dict(seen=seen,rows=n,db_bytes=dbbytes,warmup_ms=warm,samples_ms=timings,stats={m:summary(timings[m]) for m in MODES})
        report['results'].append(stage)
        report['elapsed_s'] = time.monotonic()-START

        log(n,stage['stats'])
        if not all(set(map(int,key.split(','))) & {6,7,8,9} and 1 in map(int,key.split(','))
                   for key in seen['semantic']):
            raise AssertionError('Hybrid reader lost best semantic or all literal hits')
        assert list(seen['lexical']) == ['9,8,7,6']
    return report


if __name__ == '__main__':
    with TemporaryDirectory(prefix='recall-scale-') as tmp:
        print(json.dumps(run(Path(tmp))))
