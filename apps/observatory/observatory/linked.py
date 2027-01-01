"""One local lookup per eligible request. No transcript store, directory export or writeback."""
import os
import re
import secrets
import time
import unicodedata
from pathlib import Path

from pydantic import Field, ValidationError

from . import identities, spaces
from .handoff import millis
from .private_reader import private_reader
from .storage import Store


# The adapter strips a supported leading transport envelope. Never send
# residual host metadata, injected context or replay blocks to an embedder.
WRAPPED = re.compile(r'Observatory ·|⟦openclaw:|\[\[OPENCLAW_INTERNAL_CONTEXT_|<active_memory_plugin>|'
                     r'^\s*(?:OpenClaw runtime context:|(?:Replied message|Forwarded message|Forwarded message context|Thread starter|Chat history since last reply|Reply chain|Thread context|Thread history|Reply context)\s*(?:\([^\r\n)]*\))?\s*:|Conversation info(?: \(untrusted metadata\))?:|'
                     r'Sender \(untrusted metadata\):|\[Inter-session message\]|\[Spawning-parent assignment\]|'
                     r'\[Current message - only)', re.I | re.M)


# Leave time inside the connector’s 1.5 s timeout for transport and the final
# controls/link checks, neither of which can be skipped on a slow read.
OPTIONAL_SECONDS = 1.15


def controls(store):
    with store.connection() as db:
        return db.execute("""SELECT recall, recall AND capture AND paused IS NULL, generation
                             FROM notebook CROSS JOIN runtime WHERE singleton=1 AND runtime.id=1""").fetchone()


class UnifiedQuery(identities.Conversation):
    cue: str = Field(max_length=2000)
    mentionCue: str | None = Field(default=None, max_length=2000)


def words(text):
    return set(re.findall(r"[^\W_]{3,}", unicodedata.normalize("NFKC", text).casefold())) - {
        "the", "and", "for", "this", "that", "you", "what", "would", "could", "with", "have", "are",
        "how", "your", "can", "will", "from", "about", "please", "our", "was", "not", "when", "should", "prefer"}


class LinkedReader:
    def __init__(self, root, instance, token, semantic=None, *, unified, semantic_space=None):
        if unified is not True:
            raise ValueError('Explicit unified recall required')
        self.semantic = semantic
        self.semantic_space = semantic_space
        if not re.fullmatch('[0-9a-f]{64}', token) or not re.fullmatch('[a-zA-Z0-9._:-]{1,80}', instance):
            raise ValueError('Set a local reader token and instance')
        self.root, self.instance, self.token = root, instance, token

    def valid(self, header):
        return bool(self.token and header.isascii() and secrets.compare_digest(header, 'Bearer ' + self.token))

    def project(self, query):
        from . import recall
        try:
            item = UnifiedQuery.model_validate(query)
        except ValidationError:
            return None
        deadline = time.monotonic() + OPTIONAL_SECONDS
        a, b = item.observer, item.sender
        if (a.harness != 'openclaw' or a.instance != self.instance or b.instance != self.instance or
                not (b.harness == 'openclaw' or b.harness == 'discord' and b.kind == 'human')):
            return None
        if WRAPPED.search(item.cue) or WRAPPED.search(item.mentionCue or ''):
            return None
        pair = identities.Conversation(observer=a, sender=b)
        match = identities.resolve(self.root, pair)
        response = dict(cards=None, memories=[], mentions=[])
        if match:
            store = spaces.lookup(self.root, match.space)
            before = controls(store)
            if not before:
                return None
            enabled, capture, generation = before
            if enabled:
                model = self.semantic if self.semantic_space in (None, match.space) else None
                response = recall.project(store, match, item, model, deadline)
                if response is None or before != controls(store):
                    return None  # Policy changed during the optional embedding request.
            if capture and b.kind == 'human':
                response['binding'] = match.capture_binding(generation)
            if match != identities.resolve(self.root, pair):
                return None
        reply = dict(scope=pair.model_dump(), expiresAt=millis() + 900, **response)
        if len(recall.encode(reply)) > 65536:
            return None
        return reply


def reader(grant):
    return private_reader(grant, '/local/v1/linked', 16384)


def cue_model():
    from . import model_routes, semantic
    if not (folder := os.getenv('OBSERVATORY_CUE_KEYS')):
        return semantic.configured(), None
    space = os.environ['OBSERVATORY_CUE_SPACE']
    if not re.fullmatch('[0-9a-f]{32}', space):
        raise ValueError('Set a specific notebook for semantic recall')
    approved = os.environ['OBSERVATORY_CUE_OPENAI'] == 'yes'
    routes = model_routes.Routes(Path(folder), allow_openai=approved, embedding_only=True,
                                llama_origin=os.environ['OBSERVATORY_LLAMA_ORIGIN'],
                                reserved=(os.environ['OBSERVATORY_LINK_TOKEN'],))
    if routes.external != approved:
        raise ValueError('Check cue provider')
    revision = os.environ['OBSERVATORY_EMBED_REVISION']
    model = routes.embedder(revision, budget_ms=int(os.environ['OBSERVATORY_EMBED_MS']))
    if os.getenv('OBSERVATORY_CUE_LEGACY') == 'yes':
        if approved or routes.llama_origin != model_routes.LOCAL:
            raise ValueError('Local legacy index required')
        model.revision = revision  # Pre-role worker stores the unprefixed revision.
    return model, space


def factory():
    if os.getenv('OBSERVATORY_RECALL') != 'unified':
        raise ValueError('Set OBSERVATORY_RECALL=unified')
    # Attach to an existing owner-managed installation. Never initialize or migrate here.
    root = Store(Path(os.environ['OBSERVATORY_CONFIG']), Path(os.environ['OBSERVATORY_DATA']))
    spaces.require_current(root)
    model, space = cue_model()
    return reader(LinkedReader(root, os.environ['OBSERVATORY_INSTANCE'], os.environ['OBSERVATORY_LINK_TOKEN'],
                               model, unified=True, semantic_space=space))
