"""Stateless memory worker transports for explicitly selected roles.

The operator selects intake and optional dream roles. Provider destinations and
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
    return openai_generate(role, prompt, payload, schema, os.environ['OPENAI_API_KEY'])


def openai_generate(role, prompt, payload, schema, key, *, tokens=2048, timeout=60, context=None,
                    temperature=None, top_p=None, reasoning_effort=None):
    if role.provider != 'openai' or not key:
        raise llama.Failure('provider-disabled')
    message = json.dumps(payload, ensure_ascii=False)
    if context is not None and len(prompt.encode()) + len(message.encode()) + 256 + tokens > context:
        raise llama.Failure('context-budget')
    body = dict(model=role.model, instructions=prompt, input=message, store=False,
                max_output_tokens=tokens, text={"format": dict(type="json_schema", name="card",
                                                             strict=True, schema=schema)})
    if temperature is not None:
        body['temperature'] = temperature
    if top_p is not None:
        body['top_p'] = top_p
    if reasoning_effort is not None:
        body['reasoning'] = {'effort': reasoning_effort}
    headers = {"Authorization": "Bearer " + key}
    data = llama.request_json(OPENAI + "/v1/responses", headers, body, timeout)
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
