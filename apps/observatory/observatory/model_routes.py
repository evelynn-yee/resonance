"""Operator-only worker routes. A credential belongs to an area AND a destination.

Never read these from a notebook, the web app, or a caller-controlled path.
"""
import json
import os
from pathlib import Path
import re
import stat

from pydantic import SecretStr

from . import llama, memory_inference as mi, semantic

AREAS = ('embedding', 'interpretation', 'classification', 'salience', 'fit_review',
         'organization', 'reflection', 'evidence_review', 'consolidation', 'authored_comparison')
LOCAL = 'http://pilot-model:8080'


class Role(mi.Interpreter):
    area: str


def read_binding(folder, area):
    # One atomic file per role: changing a model and its key cannot tear.
    path = folder / ('model-' + area)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
        meta = os.fstat(f.fileno())
        if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_nlink != 1
                or stat.S_IMODE(meta.st_mode) not in (0o400, 0o600)):
            raise ValueError('Unsafe key file')
        raw = f.read(1025)
    route, _, key = raw.partition(b'\n')
    key = key.removesuffix(b'\n')
    if not re.fullmatch(rb'[!-~]{1,512}', key):
        raise ValueError('Missing or invalid credential')
    provider, _, model = route.decode('ascii').partition('/')
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_./:+-]{0,179}', model) or '//' in model or model.endswith('/'):
        raise ValueError('Expected provider/model')
    role = Role(area=area, provider=provider, model=model)
    return role, SecretStr(key.decode('ascii'))


class Routes:
    def __init__(self, folder: Path, *, allow_openai=False, reserved=()):
        meta = folder.lstat()
        if (not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid()
                or stat.S_IMODE(meta.st_mode) != 0o700):
            raise ValueError('Expected a private model key directory')
        self.roles, self._keys = {}, {}
        for area in AREAS:
            try:
                role, key = read_binding(folder, area)
            except (ValueError, OSError):
                # Do not propagate file contents or validation inputs to the CLI.
                raise ValueError(f'Check private model binding: {area}') from None
            if role.provider == 'openai' and not allow_openai:
                raise ValueError(f'OpenAI not authorized: {area}')
            if key.get_secret_value() in reserved or any(
                    key == other and self.roles[name].provider != role.provider
                    for name, other in self._keys.items()):
                raise ValueError('Do not reuse service or cross-provider credentials')
            self.roles[area], self._keys[area] = role, key
        self.external = any(r.provider == 'openai' for r in self.roles.values())

    def _key(self, role):
        if not isinstance(role, Role) or self.roles.get(role.area) != role:
            raise ValueError('Unconfigured role')
        return self._keys[role.area].get_secret_value()

    def embedder(self, revision):
        if not revision or not re.fullmatch(r'[\w.:/+-]{1,180}', revision):
            raise ValueError('Set an explicit embedding revision')
        role = self.roles['embedding']
        url = mi.OPENAI if role.provider == 'openai' else LOCAL
        profile = llama.Profile(url=url, model=role.model)
        return semantic.Semantic(profile, key=self._key(role), revision=role.provider + ':' + revision)

    def generate(self, role, profile, prompt, payload, schema):
        key = self._key(role)
        if role.area == 'embedding':
            raise ValueError('Embedding credentials are not for generation')
        if role.provider == 'openai':
            return mi.openai_generate(role, prompt, payload, schema, key)
        if profile.url != LOCAL:
            raise ValueError('Local origin changed')
        local = profile.model_copy(update=dict(model=role.model, prompt=prompt, output=schema))
        return llama.generate(local, json.dumps(payload, ensure_ascii=False), key=key)
