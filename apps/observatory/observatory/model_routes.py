"""Operator-only worker routes. A credential belongs to an area AND a destination.

Never read these from a notebook, the web app, or a caller-controlled path.
"""
from hashlib import sha256
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import re
import stat
from types import MappingProxyType
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator

from . import llama, memory_inference as mi, policy, semantic

AREAS = ('embedding', 'interpretation', 'classification', 'salience', 'fit_review',
         'organization', 'reflection', 'evidence_review', 'consolidation', 'authored_comparison')
LOCAL = 'http://pilot-model:8080'


def validate_origin(value):
    """One exact, canonical operator origin. Never resolve a destination from a key file."""
    if (not isinstance(value, str) or len(value) > 300
            or not re.fullmatch(r'https?://[a-z0-9.-]+(?::[1-9][0-9]{0,4})?', value)):
        raise ValueError('Expected a dedicated llama origin')
    url = urlsplit(value)
    host = url.hostname
    if (not host or len(host) > 253 or host == 'api.openai.com' or url.port == 0
            or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', part)
                   for part in host.split('.'))):
        raise ValueError('Expected a dedicated llama origin')
    if re.fullmatch(r'[0-9.]+', host):
        IPv4Address(host)  # No abbreviated or octal IPv4 spellings.
    return value


def _pin(origin):
    return sha256(origin.encode('ascii')).hexdigest()


class Embedding(policy.Strict):
    context: int | None = Field(default=None, ge=512, le=131072)
    timeout: float = Field(default=.25, ge=.1, le=180)


class Generation(policy.Strict):
    model_config = dict(str_strip_whitespace=False, validate_default=True)
    context: int = Field(default=16384, ge=512, le=131072)
    tokens: int = Field(default=1024, ge=16, le=32768)
    timeout: float = Field(default=100, ge=.1, le=180)
    temperature: float | None = Field(default=0, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    top_k: int | None = Field(default=None, ge=0, le=1000)
    seed: int | None = Field(default=None, ge=0, le=2147483647)
    reasoning_effort: Literal['none', 'minimal', 'low', 'medium', 'high', 'xhigh'] | None = None
    revision: str | None = Field(default=None, pattern=r'^[A-Za-z0-9_.:-]{1,80}$')

    @model_validator(mode='after')
    def fits(self):
        if self.tokens + 256 >= self.context:
            raise ValueError('No room for input')
        return self


class Role(mi.Interpreter):
    area: str
    settings: Generation | Embedding = Generation()


def _settings(area, provider, origin, options):
    if not isinstance(options, dict) or None in options.values():
        raise ValueError('Expected settings object')
    remote = provider == 'openai'
    if not remote and options.pop('origin_sha256', _pin(LOCAL)) != _pin(origin):
        raise ValueError('Rebind this key to the selected operator origin')
    if area == 'embedding':
        return Embedding(**({'timeout': 60 if remote else .25} | options))
    if remote:
        if {'seed', 'top_k'} & options.keys():
            raise ValueError('Unsupported OpenAI option')
        options = dict(tokens=2048, timeout=60, temperature=None) | options
    elif 'reasoning_effort' in options:
        raise ValueError('Unsupported llama option')
    return Generation(**options)


def read_binding(folder, area, origin=LOCAL):
    # One atomic file per role: changing a model, its settings and key cannot tear.
    path = folder / ('model-' + area)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        meta = os.fstat(f.fileno())
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_nlink != 1
                or stat.S_IMODE(meta.st_mode) not in (0o400, 0o600)):
            raise ValueError('Unsafe key file')
        raw = f.read(4097)
    lines = raw.removesuffix(b'\n').split(b'\n')
    if len(raw) > 4096 or len(lines) not in (2, 3):
        raise ValueError('Expected one complete binding')
    route, key = lines[:2]
    if not re.fullmatch(rb'[!-~]{1,512}', key):
        raise ValueError('Missing or invalid credential')
    provider, _, model = route.decode('ascii').partition('/')
    if (provider not in ('llama', 'openai') or not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_./:+-]{0,179}', model)
            or '//' in model or model.endswith('/')):
        raise ValueError('Expected provider/model')
    options = json.loads(lines[2].decode('ascii'), object_pairs_hook=policy._unique) if len(lines) == 3 else {}
    role = Role(area=area, provider=provider, model=model, settings=_settings(area, provider, origin, options))
    return role, SecretStr(key.decode('ascii'))


class Routes:
    def __init__(self, folder: Path, *, allow_openai=False, reserved=(), llama_origin=LOCAL, embedding_only=False):
        if type(allow_openai) is not bool or type(embedding_only) is not bool:
            raise ValueError('Explicit role authorization required')
        self._origin = validate_origin(llama_origin)
        meta = folder.lstat()
        if (not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid()
                or stat.S_IMODE(meta.st_mode) != 0o700):
            raise ValueError('Expected a private model key directory')
        roles, self._keys = {}, {}
        for area in ('embedding',) if embedding_only else AREAS:
            try:
                role, key = read_binding(folder, area, self._origin)
            except (ValueError, OSError, RecursionError, TypeError):
                # Do not propagate file contents or validation inputs to the CLI.
                raise ValueError(f'Check private model binding: {area}') from None
            if role.provider == 'openai' and not allow_openai:
                raise ValueError(f'OpenAI not authorized: {area}')
            if key.get_secret_value() in reserved or any(
                    key == other and roles[name].provider != role.provider
                    for name, other in self._keys.items()):
                raise ValueError('Do not reuse service or cross-provider credentials')
            roles[area], self._keys[area] = role, key
        self.roles = MappingProxyType(roles)
        self.external = any(r.provider == 'openai' for r in roles.values())

    @property
    def llama_origin(self):
        return self._origin

    def _key(self, role):
        if not isinstance(role, Role) or self.roles.get(role.area) != role:
            raise ValueError('Unconfigured role')
        return self._keys[role.area].get_secret_value()

    def embedder(self, revision, budget_ms=100):
        if not isinstance(revision, str) or not re.fullmatch(r'[\w.:/+-]{1,180}', revision):
            raise ValueError('Set an explicit embedding revision')
        role = self.roles['embedding']
        url = mi.OPENAI if role.provider == 'openai' else self._origin
        revision = role.provider + ':' + revision
        if role.provider == 'llama' and url != LOCAL:
            # Do not silently reuse a vector space after changing servers.
            revision += '@' + _pin(url)
        s = role.settings
        profile = llama.Profile(url=url, model=role.model, timeout=s.timeout, context=s.context or 8192)
        return semantic.Semantic(profile, budget_ms, key=self._key(role), revision=revision,
                                 context=s.context, timeout=s.timeout)

    def generate(self, role, profile, prompt, payload, schema):
        key = self._key(role)
        if role.area == 'embedding':
            raise ValueError('Embedding credentials are not for generation')
        s = role.settings
        if role.provider == 'openai':
            return mi.openai_generate(role, prompt, payload, schema, key, tokens=s.tokens, timeout=s.timeout,
                                      context=s.context, temperature=s.temperature, top_p=s.top_p,
                                      reasoning_effort=s.reasoning_effort)
        if profile.url != self._origin:
            raise ValueError('Local origin changed')
        local = profile.model_copy(update=dict(model=role.model, prompt=prompt, output=schema,
                                               context=s.context, tokens=s.tokens, timeout=s.timeout,
                                               temperature=s.temperature))
        return llama.generate(local, json.dumps(payload, ensure_ascii=False), key=key,
                              top_p=s.top_p, top_k=s.top_k, seed=s.seed)
