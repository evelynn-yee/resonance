"""Bounded, role-authenticated generation. No redirects, inherited proxies or model tools."""
import json
import time
from urllib.parse import urlsplit

import httpx
from pydantic import Field, field_validator

from . import diagnostics
from .policy import Strict, _unique


class Profile(Strict):
    model_config = dict(str_strip_whitespace=False, validate_default=True)

    url: str = Field(max_length=300)
    model: str = Field(min_length=1, max_length=180, pattern=r"^[\w./:+-]+$")
    prompt: str = ''
    output: dict | None = None
    context: int = Field(default=8192, ge=512, le=131072)
    tokens: int = Field(default=384, ge=64, le=1024)
    timeout: float = Field(default=60, ge=0.1, le=180)
    temperature: float = Field(default=0, ge=0, le=1)

    @field_validator('url')
    @classmethod
    def endpoint(cls, v):
        u = urlsplit(v)
        if (u.scheme not in ('http','https') or not u.hostname or u.username is not None
                or u.query or u.fragment or u.path.rstrip('/') not in ('','/v1')
                or u.port == 0 or '\\' in v or any(c.isspace() for c in v)):
            raise ValueError('Use the dedicated server origin')
        return f'{u.scheme}://{u.netloc}'


class Failure(Exception):
    pass


def request_json(url, headers, body, timeout):
    deadline = time.monotonic()+timeout
    try:
        with httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False) as client:
            with client.stream("GET" if body is None else "POST", url,
                               headers=headers, json=body) as r:
                if r.status_code != 200:
                    raise Failure('http-'+str(r.status_code))
                buf = bytearray()
                for chunk in r.iter_bytes():
                    if time.monotonic() > deadline:
                        raise Failure('timeout')
                    if len(buf)+len(chunk) > 2_000_000:
                        raise Failure('response-too-large')
                    buf.extend(chunk)
                return json.loads(buf, object_pairs_hook=_unique)
    except httpx.TimeoutException:
        raise Failure('timeout') from None
    except httpx.HTTPError:
        raise Failure('disconnected') from None
    except (ValueError, RecursionError):
        raise Failure('invalid-envelope') from None


def generate(p, message, *, key, area=None, top_p=None, top_k=None, seed=None):
    if not key or not p.prompt or not p.output:
        raise Failure('missing-binding-or-schema')
    if len(p.prompt.encode()) + len(message.encode()) + 256 + p.tokens > p.context:
        raise Failure('context-budget')
    body = dict(model=p.model, messages=[dict(role='system', content=p.prompt),
                dict(role='user', content=message)], temperature=p.temperature, stream=False,
                max_tokens=p.tokens, chat_template_kwargs={'enable_thinking':False})
    for name, value in (('top_p', top_p), ('top_k', top_k), ('seed', seed)):
        if value is not None:
            body[name] = value
    body['response_format'] = dict(type='json_schema', json_schema=dict(
        name='notebook', strict=True, schema=p.output))
    data = diagnostics.measured(area, lambda: request_json(
        p.url + '/v1/chat/completions', {'Authorization': 'Bearer ' + key}, body, p.timeout))
    try:
        choice, = data['choices']
        msg = choice['message']
        if data['model'] != p.model or choice['finish_reason'] != 'stop' or msg.get('tool_calls'):
            raise Failure('incomplete-or-wrong-model')
        raw = msg['content']
        if not isinstance(raw,str) or not 1 <= len(raw) <= 4096:
            raise Failure('invalid-output')
        return raw
    except (TypeError, KeyError, ValueError, AttributeError):
        raise Failure('invalid-envelope') from None
