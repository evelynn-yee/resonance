"""The same input must be valid at acceptance and at the first provider call."""
import re


def valid_source(value):
    return (isinstance(value, str) and 1 <= len(value) <= 800 and bool(value.strip())
            and 'Observatory ·' not in value
            and all(c.isprintable() or c in '\n\r\t' for c in value))


# A single retrieved permission can contradict a newer boundary. Do not
# serve grant-like language as standalone guidance, even via expansion.
# This English backstop can suppress ambiguous text, never establish consent.
GRANT = re.compile(
    r"\b(?:permissions?|permi(?:t|ts|tted|tting)|authori[sz]\w*|consent\w*|allow(?:s|ed|ing)?|"
    r"(?:just|only) (?:that|this) (?:one|line)|approv(?:e[ds]?|al)|go[ -]ahead|green light|gave (?:me |us )?(?:the )?ok(?:ay)?|"
    r"(?:i|we|you|the assistant) (?:have leave to|(?:am|are|was|were) free to|(?:may|can|could) (?:edit|rewrite|change|alter|access|share|send|post|publish|contact|use)))\b", re.I)


# Signal an additional check, never infer scope or grant permission from wording.
WITHDRAWAL = re.compile(
    r"\b(?:never (?:again )?(?:rewriting|editing|changing|sharing|sending|using|publishing)|only ask questions|"
    r"no longer|no (?:\w+ ){0,3}(?:rewrites?|edits?|changes?|access)|never (?:again |to )?(?:rewrite|alter|edit|change|send|share|post|publish|contact|use|touch|access)|"
    r"(?:cease|stop|stopped) (?:editing|rewriting|sharing|sending|using|publishing)|"
    r"(?:withdraw|withdrew|withdrawn|revok\w*|rescind\w*|cancel\w*) (?:\w+ ){0,3}(?:permission|consent|access)|"
    r"(?:not to|do not|must not|don['’]t|cannot|can['’]t) (?:rewrite|edit|change|share|send|publish|use|contact)|"
    r"(?:prohibit\w*|forbid\w*|banned) (?:\w+ ){0,2}(?:edit\w*|rewrit\w*|shar\w*|access)|"
    r"(?:none|nothing) (?:of \w+ ){0,1}(?:\w+ ){0,2}be (?:rewritten|edited|changed|shared)|"
    r"(?:questions|feedback) (?:only|instead)|(?:from now on|going forward)\b.{0,65}\b(?:not|never|only))\b", re.I)

# A signalled resumption competing with a restriction requires clarification.
RESUMPTION = re.compile(r"\b(?:later|subsequently|afterwards?|again|reinstated|restored|reversed|"
                        r"changed (?:my|their|his|her) mind|lifted (?:the )?(?:ban|restriction))\b",re.I)
