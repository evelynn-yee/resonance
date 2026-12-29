"""Owner-selected card roles. Destinations and secrets are deployment settings only."""
import hashlib
import json
import os
import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field

from . import llama
from .policy import Identifier, Strict
from .processor import Reject

OPENAI = "https://api.openai.com"


class Role(Strict):
    provider: Literal["llama", "openai"]
    model: str = Field(min_length=1, max_length=180, pattern=r"^[\w./:+-]+$")

    @property
    def label(self):
        return f"{self.provider}: {self.model}"


class Pair(Strict):
    router: Role
    interpreter: Role


class Configure(Strict):
    revision: Identifier
    roles: Pair | None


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


def settings(db):
    raw, paused = db.execute("SELECT card_models,paused FROM runtime").fetchone()
    roles = Pair.model_validate_json(raw) if raw else None
    origins = destinations()
    revision = hashlib.sha256(json.dumps([raw, origins], sort_keys=True).encode()).hexdigest()
    blocked = None
    if not roles:
        blocked = "Choose both card models first."
    elif any(role.provider not in origins for role in (roles.router, roles.interpreter)):
        blocked = "Provider unavailable. Check LLAMA_ORIGIN or OpenAI enablement and key."
    elif paused:
        blocked = "Live requests paused."
    return dict(roles=roles, origins=origins, revision=revision, blocked=blocked)


def configure(db, item):
    if settings(db)["revision"] != item.revision:
        raise Reject(409, "Card settings changed. Refresh before saving.")
    db.execute("UPDATE runtime SET card_models=?", (item.roles.model_dump_json() if item.roles else None,))


def resolve(db, revision):
    info = settings(db)
    if info["revision"] != revision or info["blocked"]:
        raise Reject(409, info["blocked"] or "Card settings changed. Confirm the destinations again.")
    return info["roles"]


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
