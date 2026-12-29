"""Stateless memory worker transports and local joint screening.

The operator selects one interpreter per invocation. Provider destinations and
credentials come only from deployment settings, never from a space or input.
"""
import json
import os
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field

from . import llama, policy

OPENAI = "https://api.openai.com"
FIT = ('supported', 'unclear', 'contradicted')
JOINT = dict(type='object', additionalProperties=False, required=[*policy.Score.model_fields, 'fit'],
             properties={**llama.SCHEMA['properties'], 'fit': dict(type='string', enum=list(FIT), maxLength=16)})


class Interpreter(policy.Strict):
    provider: Literal["llama", "openai"]
    model: str = Field(min_length=1, max_length=180, pattern=r"^[\w./:+-]+$")


def destinations():
    origins = {}
    url = os.getenv("LLAMA_ORIGIN", "").strip().rstrip("/")
    if url:
        try:
            p = llama.Profile(url=url, model="check")
            if p.url == url and urlsplit(url).hostname.rstrip(".") != "api.openai.com":
                origins["llama"] = url
        except ValueError:
            pass
    if os.getenv("ENABLE_OPENAI") == "yes" and os.getenv("OPENAI_API_KEY", "").strip():
        origins["openai"] = OPENAI
    return origins


def generate(role, prompt, payload, schema):
    """Use a closed output shape and no tools. Never forward a failed request."""
    origin = destinations().get(role.provider)
    if not origin:
        raise llama.Failure("provider-disabled")
    message = json.dumps(payload, ensure_ascii=False)
    if role.provider == "llama":
        p = llama.Profile(url=origin, model=role.model, prompt=prompt)
        return llama.generate(p.model_copy(update={"output": schema}), message)
    body = dict(model=role.model, instructions=prompt, input=message, store=False,
                max_output_tokens=2048, text={"format": dict(type="json_schema", name="card",
                                                             strict=True, schema=schema)})
    headers = {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]}
    data = llama.request_json(OPENAI + "/v1/responses", headers, body, 60)
    try:
        if (data["status"] != "completed" or data.get("error")
                or not re.fullmatch(re.escape(role.model) + r"(-\d{4}-\d{2}-\d{2})?", data["model"])):
            raise llama.Failure("incomplete-or-wrong-model")
        msg, = [m for m in data["output"] if m["type"] != "reasoning"]
        part, = msg["content"]
        if (msg["type"] != "message" or msg["role"] != "assistant" or part["type"] != "output_text"
                or not isinstance(part["text"], str) or not 1 <= len(part["text"]) <= 4096):
            raise llama.Failure("invalid-output")
        return part["text"]
    except (KeyError, TypeError, ValueError):
        raise llama.Failure("invalid-envelope") from None


def joint_score(profile, text, reading):
    """Keep the interpretation separate from evidence; validate fit and salience independently."""
    payload = json.dumps(dict(memory=text, interpretation=reading), ensure_ascii=False)
    raw = llama.generate(profile, payload)
    if not isinstance(raw, str) or len(raw) > 4096:
        raise ValueError('Invalid joint score')
    data = json.loads(raw, object_pairs_hook=policy._unique)
    if not isinstance(data, dict) or data.get('fit') not in FIT:
        raise ValueError('Missing or invalid source fit')
    fit = data.pop('fit')
    score = policy.Score.model_validate(data)
    return policy.route(score.model_dump_json(), threshold=profile.threshold), fit
