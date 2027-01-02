"""Stateless, direct OpenAI transport for explicitly bound notebook roles."""
import json
import re

from . import diagnostics, llama

OPENAI = "https://api.openai.com"


def openai_generate(role, prompt, payload, schema, key):
    if role.provider != 'openai' or role.area == 'embedding' or not key:
        raise llama.Failure('provider-disabled')
    settings = role.settings
    message = json.dumps(payload, ensure_ascii=False)
    if len(prompt.encode()) + len(message.encode()) + 256 + settings.tokens > settings.context:
        raise llama.Failure('context-budget')
    body = dict(model=role.model, instructions=prompt, input=message, store=False,
                max_output_tokens=settings.tokens, text={"format": dict(type="json_schema", name="card",
                                                             strict=True, schema=schema)})
    if settings.temperature is not None:
        body['temperature'] = settings.temperature
    if settings.top_p is not None:
        body['top_p'] = settings.top_p
    if settings.reasoning_effort is not None:
        body['reasoning'] = {'effort': settings.reasoning_effort}
    headers = {"Authorization": "Bearer " + key}
    data = diagnostics.measured(role.area, lambda: llama.request_json(
        OPENAI + "/v1/responses", headers, body, settings.timeout))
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
