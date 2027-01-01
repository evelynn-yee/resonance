"""Optional, worker-private reuse of first-level reductions and opt-in theme comparisons."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import re
import time

from . import hybrid as journal_dream, llama, memory_inference, memory_models as mm


class DreamBudgetExceeded(ValueError):
    pass


@dataclass(frozen=True)
class Policy:
    revision: str
    refresh_every: int
    max_calls: int

    def __post_init__(self):
        if (not isinstance(self.revision, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}', self.revision)
                or type(self.refresh_every) is not int or not 2 <= self.refresh_every <= 30
                or type(self.max_calls) is not int or not 1 <= self.max_calls <= 100_000):
            raise ValueError('Supply a revision, refresh interval (2–30) and call limit (1–100000)')


class Models(mm.Models):
    """Single worker, one immutable route per process. No disk or shared cache."""
    hybrid = False  # Preserve the legacy explicit opt-in unless hybrid is selected.
    LIMIT = 4096
    TTL = 7 * 86400

    def __init__(self, *args, policy, hybrid=False, reuse=True, **kwargs):
        super().__init__(*args, **kwargs)
        if not isinstance(policy, Policy):
            raise ValueError('Explicit incremental policy required')
        if type(hybrid) is not bool or type(reuse) is not bool:
            raise ValueError('Choose a dream mode and reuse policy explicitly')
        self.hybrid, self.reuse = hybrid, reuse
        self.policy = policy
        self._next = self._subject = None
        self._previous = {}
        self._transport = (self.external, self.generate)
        self._withdrawals = None
        self.blocked = False
        self.deferred = None
        self.clear()

    def clear(self):
        self._previous.clear()
        self._age = 0
        self._expires = 0

    def prune(self, db):
        # Exact source matching already prevents use after withdrawal. Also
        # release obsolete references on the worker's next pass while idle.
        if not self._previous:
            return
        if time.monotonic() >= self._expires:
            self.clear()
            return
        count = db.execute("SELECT count(*) FROM experiences WHERE state='withdrawn'").fetchone()[0]
        if count != self._withdrawals:
            current = {r[0] for r in db.execute("SELECT id FROM memories WHERE kind='interpretation' AND state='current'")}
            self._previous = {k:v for k,v in self._previous.items() if current.issuperset(v[0])}
            self._withdrawals = count

    @contextmanager
    def cycle(self, space, *, refresh=False, spent=0):
        if self._next is not None or not space:
            raise ValueError('Expected one active notebook')
        if self.external is not self._transport[0] or self.generate is not self._transport[1]:
            self.clear()
            self._transport = (self.external, self.generate)
        if not self.reuse or refresh or self._age >= self.policy.refresh_every or time.monotonic() >= self._expires:
            self.clear()
        self.deferred = None
        self._space = space
        self.full = self._age == 0
        self._next = {}
        if type(spent) is not int or not 0 <= spent <= self.policy.max_calls:
            self._next = None
            raise ValueError('Invalid prior reflection count')
        self.calls, self.hits, self.theme_hits = spent, 0, 0
        try:
            yield
            # The outermost context exits only AFTER SQLite committed.
            self._previous = self._next if self.reuse else {}
            if self.full:
                self._expires = time.monotonic() + self.TTL
            self._age += 1
            self.blocked = False
        except BaseException:
            self.clear()
            self.blocked = True
            raise
        finally:
            self._subject = self._space = self._next = None

    def select(self, subject):
        if self._next is None or not subject:
            raise ValueError('Expected an active dream and subject')
        self._subject = subject

    def _key(self, subject, role, prompt, payload, group):
        p = self.profile
        request = [self._space, self.hybrid, subject, self.policy.revision, getattr(role, 'area', None), role.provider, role.model,
                   p.url, p.tokens, p.context, p.temperature, mm.COMMON + prompt,
                   payload, mm._cited(mm._ids(group))]
        return sha256(json.dumps(request, ensure_ascii=False).encode()).digest()

    def preflight(self, decks, checkpoint):
        """Reject a known overrun before scoring. Later gates are data dependent."""
        minimum = self.calls
        passes = journal_dream.passes if self.hybrid else mm.passes
        for (subject, view), readings in decks.items():
            kind = 'soul' if view == 'self' else view
            items = [dict(id=x['id'], value=x['value']) for x in readings.values()]
            if mm.limit_field(kind, items):
                minimum += 1  # At least one original-source selection, never cached.
            for scope, final, prompt in passes(kind, items):
                checkpoint()
                groups = self._groups(scope, 'items', items, final, prompt)
                if len(groups) == 1:
                    minimum += 1  # factual screen or first-person draft
                else:
                    for group in groups:
                        key = self._key(subject, self.reflector, prompt, dict(scope, items=group), group)
                        minimum += key not in self._previous
                if minimum > self.policy.max_calls:
                    raise DreamBudgetExceeded('First pass exceeds reflection call limit')

    def _call(self, role, prompt, payload, schema, checkpoint=None):
        # select() is called after local scoring, before field inference.
        if self._subject is None:
            return super()._call(role, prompt, payload, schema, checkpoint)

        def charge():
            if checkpoint is not None:
                checkpoint()  # A cancelled dispatch has not consumed a generation.
            if self.calls >= self.policy.max_calls:
                raise DreamBudgetExceeded('Reflection call limit reached')
            self.calls += 1

        return super()._call(role, prompt, payload, schema, charge)

    def _leaf(self, role, prompt, payload, group, checkpoint):
        if self._next is None or not self.reuse:
            return super()._leaf(role, prompt, payload, group, checkpoint)
        if self._subject is None:
            raise ValueError('Missing subject')
        if checkpoint is not None:
            checkpoint()
        origins = memory_inference.destinations()
        if self.routes is None and (origins.get('llama') != self.profile.url or
                (role.provider == 'openai' and self.external is memory_inference.generate
                 and 'openai' not in origins)):
            raise llama.Failure('provider-disabled')
        key = self._key(self._subject, role, prompt, payload, group)
        if key in self._previous:
            self.hits += 1
            saved = self._previous[key]
        else:
            note = super()._leaf(role, prompt, payload, group, checkpoint)
            saved = (tuple(mm._ids(group)), json.dumps(note, ensure_ascii=False))
        if len(self._next) < self.LIMIT:
            self._next[key] = saved
        return json.loads(saved[1])

    def theme_cache(self, kind, role, prompt, payload, refs, embedder, seed_pass):
        """Scope by exact ordered pair, sources, model route and embedding revision."""
        if not self.reuse or self._next is None:
            return None,None
        from .memory_store import revision
        scope = [kind,seed_pass,embedder.profile.model,revision(embedder),payload]
        key = self._key(self._subject,role,'theme-pair-v1:'+prompt,scope,[dict(citations=refs)])
        saved = self._previous.get(key)
        if saved is None:
            return key,None
        self.remember_theme(key,refs,saved[1])
        self.theme_hits += 1
        return key,saved[1]

    def remember_theme(self, key, refs, verdict):
        if len(self._next)<self.LIMIT:
            self._next[key] = (refs,verdict)
