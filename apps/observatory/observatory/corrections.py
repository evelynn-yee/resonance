"""English vetoes only. Never construct a restriction, grant or timeline here."""
import re

from .memory_text import GRANT, WITHDRAWAL


# 'No longer allow' and 'revoked permission' are not fresh grants. Remove
# only that phrase for the *grant* test; a second grant still vetoes the text.
_REVOKED = re.compile(
    r"\b(?:(?:no longer|never|do not|don['’]t) (?:allow|permit|authori[sz]e)|"
    r"(?:withdr(?:ew|aw|awn)|revok\w*|rescind\w*|cancel\w*) (?:\w+ ){0,3}(?:permission|consent|access))\b", re.I)
_FORWARD = re.compile(r'\b(?:from (?:now|today|this point) (?:on|forward)|going forward|henceforth|in future|in the future)\b', re.I)
_CHANGED = re.compile(r'\b(?:now|no longer|anymore|any more|revok\w*|withdr\w*)\b', re.I)
_TEMPORARY = re.compile(r'\b(?:today|tonight|this (?:time|week|month|session)|for now|until \w+)\b', re.I)
_NEGATIVE = re.compile(r"\b(?:never|no|not|don['’]t|can['’]t|cannot|without|prohibit\w*|forbid\w*|stop\w*)\b", re.I)
# A proposal or a claimed habit of doing the task can revive an old grant
# even when a paraphrase no longer contains any permission vocabulary.
_DELEGATED = re.compile(
    r'\b(?:ask\w*|offer\w*|propos\w*|volunteer\w*|initiati\w*|suggest\w*|decid\w*|cho(?:se|ose)|'
    r'want\w*|request\w*|agreed|before|willing|ready|happy)\b[^.!?;]{0,65}\b'
    r'(?:rewrit\w*|rewrot\w*|revis(?:e[ds]?|ing|ion)|edit(?:ed|ing|s)?|publish\w*|'
    r'shar(?:e[ds]?|ing)|send\w*|post(?:ed|ing)?|access\w*|contact\w*|alter\w*|chang\w*|delete\w*)\b|'
    r'\b(?:i|we) (?:will |often |usually )?(?:rewr(?:it\w*|ot\w*)|revis(?:e[ds]?|ing)|edit(?:ed)?)\b', re.I)


def grant(text):
    return bool(GRANT.search(_REVOKED.sub('', text)))


def risky(text):
    return grant(text) or any(_DELEGATED.search(clause) and not WITHDRAWAL.search(clause)
                              for clause in re.split(r'[.!?;]|\b(?:but|however|yet)\b', text, flags=re.I))


def preserves_limit(source, reading):
    """Check for lost polarity or timing, not whether consent really changed."""
    if not WITHDRAWAL.search(source):
        return True
    if not WITHDRAWAL.search(reading) or grant(reading):
        return False
    if _NEGATIVE.search(source) and not _NEGATIVE.search(reading):
        return False
    if _FORWARD.search(source) and not (_FORWARD.search(reading) or _CHANGED.search(reading)):
        return False
    return all(m[0].casefold() in reading.casefold() for m in _TEMPORARY.finditer(source))


def grounded(text, cited, originals):
    """Do not let another field launder a proposal or discard explicit timing."""
    if risky(text) and any(WITHDRAWAL.search(r['value']) for r in originals):
        return False
    if not WITHDRAWAL.search(text):
        return True
    limits = [r['value'] for r in cited if WITHDRAWAL.search(r['value'])]
    return bool(limits) and all(preserves_limit(source, text) for source in limits)


def unresolved(db, subject):
    """Veto a risky partner field, never import the other view's text.

    No held dialogue or held interpretation is inspected. A missing pair of
    accounts is not evidence that the old permission still applies. The
    conflict check includes archived originals and does not depend on rank,
    the cue, a card or publication order. Bound work and abstain on overflow.
    """
    if db.execute("""SELECT 1 FROM experiences e WHERE e.state IN ('pending','review') AND
            (e.subject=? OR EXISTS (SELECT 1 FROM episode_views v JOIN experiences root ON root.event=v.episode
                WHERE v.event=e.event AND root.subject=?)) LIMIT 1""", (subject,subject)).fetchone():
        return True
    if db.execute("""SELECT 1 FROM experiences e JOIN episode_views v USING(event)
            WHERE e.state='abstained' AND e.subject=? AND e.perspective='person'
            AND NOT EXISTS (SELECT 1 FROM episode_views sibling JOIN experiences r USING(event)
                WHERE sibling.episode=v.episode AND r.perspective='relationship' AND r.state='kept')
            LIMIT 1""", (subject,)).fetchone():
        return True
    rows = db.execute("""SELECT body FROM memories WHERE subject=? AND perspective IN ('person','relationship')
            AND state='current' AND kind='interpretation' LIMIT 129""", (subject,))
    return any(i == 128 or WITHDRAWAL.search(text) for i,(text,) in enumerate(rows))
