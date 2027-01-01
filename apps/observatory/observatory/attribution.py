"""Conservative English backstops for assigned versus volunteered work.

These checks can only lower confidence. The source reviewer still has to
validate what was requested, what was actually done and who did it.
"""
import re

_REQUEST = re.compile(
    r"\b(?:please|(?:can|could|will|would) you|i (?:want|prefer|need|would like)|i['’]d (?:like|prefer)|"
    r"(?:only|just) (?:ask|give|show|use)|(?:do not|don['’]t|no) (?:critique|edit|rewrite))\b|"
    r"^(?:ask|tell|give|show|use|write|explain|draw|compare|describe|summari[sz]e|clarify)\b", re.I)
_ASSIGNED = re.compile(
    r"\b(?:as (?:they |the human )?(?:asked|requested|instructed)|(?:at|on|in response to) (?:their|the|a|his|her) request|"
    r"(?:they|the human|the user|the speaker|he|she) (?:ask\w*|request\w*|want\w*|prefer\w*|instruct\w*|specified|told me)|"
    r"(?:their|the human['’]s|the user['’]s|his|her) (?:request|instruction|preference)|"
    r"(?:was|were|when) (?:asked|instructed)|the requested|in response to a request)\b", re.I)
_CHOICE = re.compile(
    r"\b(?:i (?:chose|choose|decided|opted|selected|picked|volunteered)|my choice (?:was|of)|"
    r"i (?:took the initiative|went out of my way) to)\b", re.I)
_AGENCY = re.compile(
    r"\b(?:voluntar\w*|volunteer\w*|spontaneous\w*|unprompted|unsolicited|initiative|on my own|"
    r"i (?:value|care about|prefer|prize)|matters? to me|important to me|i seem to value)\b", re.I)
_SKIP = frozenset('a an the to for of about it in on by me my they their them we he she i and as at with '
                  'use using used give gave giving tell told telling make made making please can could would will '
                  'you your that this not want prefer need is are do did how what'.split())


def _terms(text):
    return [w for w in re.findall(r'\w+', text.casefold()) if w not in _SKIP]


def _choices(text):
    # Check the object, not just presence of a request disclaimer elsewhere.
    # When someone requests a story, choosing *an orchard* can still be new;
    # choosing *a story about an orchard* attributes the form as well.
    for choice in _CHOICE.finditer(text):
        clause = re.split(r'[.;,:!?]', text[choice.end():], maxsplit=1)[0]
        words = _terms(clause)
        yield words[0] if words else None


def faithful_reply(turns, summary):
    requests = [clause for turn in turns for clause in re.split(r'[.!?;\n]', turn['human'])
                if _REQUEST.search(clause.strip())]
    if not requests:
        return True
    assigned = set(_terms(' '.join(requests)))
    choices = list(_choices(summary))
    if not (choices or _AGENCY.search(summary) or assigned.intersection(_terms(summary))):
        return True  # Not every response describes the assigned task.
    if not _ASSIGNED.search(summary) or (_AGENCY.search(summary) and not choices):
        return False
    if choices and not assigned.intersection(_terms(summary)):
        return False
    reply = set(_terms(' '.join(t['assistant'] for t in turns)))
    return all(word in reply and word not in assigned for word in choices)


def grounded(text, cited, *, values=False):
    """An assigned action alone cannot establish initiative or a value."""
    if not any(_ASSIGNED.search(r['value']) for r in cited):
        return True
    choices = list(_choices(text))
    if not (values or choices or _AGENCY.search(text)):
        return True
    if not _ASSIGNED.search(text):
        return False
    originals = {word for r in cited for word in _choices(r['value']) if word}
    return bool(choices) and all(word in originals for word in choices)
