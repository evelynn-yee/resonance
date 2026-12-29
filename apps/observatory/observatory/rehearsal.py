"""Synthetic host-side adapter rehearsal. Not an HTTP input or a trusted identity source."""
from datetime import datetime, timedelta
from typing import Literal

from pydantic import Field

from . import context
from .policy import Identifier, Strict
from .processor import Reject


class Binding(Strict):
    """Owner allowlist. The reader is kept separately, never included in a plan."""
    agent: Identifier
    channel: Identifier
    conversation: Identifier
    sender: Identifier
    subject: Identifier
    provider: Identifier
    focuses: tuple[Identifier, ...]


class Envelope(Strict):
    """Mock verified host metadata, never derived from chat text or a model."""
    agent: Identifier
    channel: Identifier
    conversation: Identifier
    sender: Identifier
    audience: tuple[Identifier, ...]
    chat_type: Literal["direct", "group"]
    purpose: Identifier
    provider: Identifier
    consent: bool
    veto: bool
    synthetic: bool


def preview(root, binding, header, turn, focus):
    """No transcript, network, cache, scheduling or writeback. Re-read each time."""
    if (not turn.synthetic or not turn.consent or turn.veto or turn.chat_type != "direct"
            or turn.audience != (binding.sender,) or turn.purpose != "private_reply"
            or any(getattr(turn, k) != getattr(binding, k)
                   for k in ("agent", "sender", "conversation", "channel", "provider"))
            or focus not in binding.focuses):
        raise Reject(403, "Outside synthetic scope.")
    query = context.Query(subject=binding.subject, purpose="private_reply", focus=focus)
    packet = context.read(root, header, query)
    if packet["observer"] != binding.agent:
        raise Reject(403, "Wrong observer.")
    # Rehearse minimal retrieval: omit broad relationship summaries.
    packet["interpretations"] = {k: v for k, v in packet["interpretations"].items() if k == focus}
    return packet


class Cadence(Strict):
    """Plan once from a trusted clock and period ledger; no actual dispatch."""
    hours: int = Field(ge=1, le=24*365)
    calls_per_period: int = Field(ge=0, le=100, default=0)

    def plan(self, queue, *, now: datetime, last: datetime | None, spent: int):
        if now.utcoffset() is None or (last is not None and last.utcoffset() is None) or spent < 0:
            raise ValueError("Expected aware clocks and nonnegative usage")
        if last is not None and now - last < timedelta(hours=self.hours):
            return []
        available = max(0, self.calls_per_period - spent)
        return [dict(card=t["card"], field=t["field"], context=t["context"])
                for t in queue if t["stage"] in ("personal", "relationship")][:available]


def check_restore(root, withdrawn):
    """Offline preflight only. Compare to an independent list, NOT the restored copy."""
    from . import spaces

    if withdrawn is None:
        raise Reject(409, "Missing withdrawal ledger.")
    for space in spaces.registry(root):
        sid = space["id"]
        if sid not in withdrawn:
            raise Reject(409, "Missing space in withdrawal ledger.")
        with spaces.lookup(root, sid).connection() as db:
            for row in db.execute("SELECT grant_id FROM card_sources"):
                if row[0] in withdrawn[sid]:
                    raise Reject(409, "Quarantine this copy: withdrawn grant present.")
