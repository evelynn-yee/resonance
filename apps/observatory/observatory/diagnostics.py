"""Owner diagnostics. No persistent telemetry, service probes or changes to evidence."""
from ctypes import Structure, c_char, c_double, c_longlong
import time

from .common import now


class _Reads(Structure):
    _fields_ = [('space', c_char * 33), ('last', c_double), ('last_hit', c_double),
                ('lookups', c_longlong), ('hits', c_longlong)]


class _Usage(Structure):
    _fields_ = [(k, c_longlong) for k in ('calls', 'missing', 'input', 'output')]


class Pilot:
    """Created once before fork. Never hold the lock over I/O or inference.

    The pilot binds a single space for all model traffic and capture. A reader
    can serve other notebooks, so its recent activity is keyed independently.
    """
    def __init__(self, ctx, roles, settings, areas):
        self.started = now()
        self.space = settings.get('PILOT_SPACE')
        self.mode = settings.get('PILOT_CAPTURE_MODE', 'human')
        self.scope = settings.get('PILOT_CAPTURE_SCOPE')
        self.roles = tuple(roles)
        self.ready = ctx.RawArray('b', len(self.roles))
        self.lock = ctx.Lock()
        self.reads = ctx.RawArray(_Reads, 128)
        self.writes = ctx.RawArray('d', 2)  # last accepted, last declined
        self.usage = dict(zip(areas, ctx.RawArray(_Usage, len(areas))))
        self.incomplete = ctx.RawValue('b', 0)  # Sticky, never cleared during this run.

    def record_read(self, sid, hit):
        key = sid.encode('ascii')
        if not self.lock.acquire(timeout=.005):
            return
        try:
            row = next((r for r in self.reads if r.space == key), None)
            if row is None:
                row = min(self.reads, key=lambda r: r.last)
                row.space, row.lookups, row.hits, row.last_hit = key, 0, 0, 0
            row.lookups += 1
            row.last = time.time()
            if hit:
                row.hits += 1
                row.last_hit = row.last
        finally:
            self.lock.release()

    def record_write(self, sid, accepted):
        if sid == self.space and self.lock.acquire(timeout=.005):
            try:
                self.writes[0 if accepted else 1] = time.time()
            finally:
                self.lock.release()

    def record_usage(self, area, usage):
        row = self.usage.get(area)
        if row is None or not self.lock.acquire(timeout=.005):
            self.incomplete.value = 1
            return
        try:
            row.calls += 1
            usage = usage if isinstance(usage, dict) else {}
            incoming = usage.get('input_tokens', usage.get('prompt_tokens'))
            outgoing = 0 if area == 'embedding' else usage.get('output_tokens', usage.get('completion_tokens'))
            if all(type(n) is int and 0 <= n <= 10**9 for n in (incoming, outgoing)):
                row.input += incoming
                row.output += outgoing
            else:
                row.missing += 1
        finally:
            self.lock.release()

    def snapshot(self, sid):
        key = sid.encode('ascii')
        bound = sid == self.space
        services = dict.fromkeys(('reader', 'writer', 'worker'), 'off')
        for role, ready in zip(self.roles, self.ready):
            if role in services and (role == 'reader' or bound):
                services[role] = 'started' if ready else 'starting'
        if not self.lock.acquire(timeout=.05):
            return None
        try:
            row = next((r for r in self.reads if r.space == key), _Reads())
            reads = dict(lookups=row.lookups, hits=row.hits, last=row.last or None,
                         last_hit=row.last_hit or None)
            writer = None
            if bound and 'writer' in self.roles:
                writer = dict(mode=self.mode, scope=self.scope, accepted=self.writes[0] or None,
                              declined=self.writes[1] or None)
            usage = {area: {k: getattr(item, k) for k, _ in _Usage._fields_}
                     for area, item in self.usage.items() if bound and item.calls}
            return dict(started=self.started, services=services, reads=reads, writer=writer,
                        usage=usage, incomplete=bool(bound and self.incomplete.value))
        finally:
            self.lock.release()


# No implicit association between separately launched processes or stores.
pilot = None


def measured(area, send):
    """Count transport attempts after local preflight, including failed requests."""
    if pilot is None:
        return send()
    data = None
    try:
        data = send()
        return data
    finally:
        pilot.record_usage(area, data.get('usage') if isinstance(data, dict) else None)


def summary(db, sid):
    last = db.execute("""SELECT created FROM memories WHERE kind='interpretation'
                         AND state='current' ORDER BY id DESC LIMIT 1""").fetchone()
    retrying, failed = db.execute('''SELECT count(*) FILTER (WHERE state='pending'),
        count(*) FILTER (WHERE state='review') FROM experiences
        WHERE state IN ('pending','review') AND reason IS NOT NULL AND attempts>0''').fetchone()
    dream = db.execute('''SELECT finished, failure IS NOT NULL failed, reflection_calls,
                         reused_batches, reused_pairs FROM dream_runs ORDER BY id DESC LIMIT 1''').fetchone()
    failures = db.execute('SELECT count(*) FROM dream_runs WHERE failure IS NOT NULL').fetchone()[0]
    return dict(as_of=now(), last_interpretation=last[0] if last else None,
                retrying=retrying, failed=failed, dream=dict(dream) if dream else None,
                failed_dreams=failures, pilot=pilot.snapshot(sid) if pilot else None)
