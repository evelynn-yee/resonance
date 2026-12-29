"""Standing context for a linked pair. No cue, ranking, generation or database writes."""
import json

from . import library, spaces, understanding

# Deliberately opt in fields here and in the consumer. New owner UI fields must
# not silently change what reaches a provider. Never traverse lens support rows.
FIELDS = {
    'soul': ('identity', 'designed_role', 'observed_patterns', 'values', 'likes', 'dislikes',
             'desires', 'curiosities', 'aspirations', 'convictions', 'uncertainties',
             'developing_interests', 'intellectual_influences', 'open_questions'),
    'person': ('preferred_name', 'aliases', 'interests', 'preferences', 'values', 'context',
               'observations', 'uncertainties'),
    'relationship': ('affection', 'trust', 'comfort', 'admiration', 'playfulness', 'mutual_influence',
                     'tension', 'boundaries', 'role', 'interaction', 'uncertainties'),
}
WINDOWS = ('enduring', 'atmosphere')
MAX_BYTES = 64 * 1024


def project(db, match):
    if spaces.agent_id(db) != match.observer:
        return None
    data = understanding.attach(db, library.snapshot(db))
    challenged = {r[0] for r in db.execute('''SELECT prior FROM reconsiderations
                 WHERE resolved IS NULL AND verdict != 'consistent' ''')}
    result = {}
    for card in data['cards']:
        kind = card['kind']
        target = match.observer if kind == 'soul' else match.subject
        if card['observer'] != match.observer or card['subject'] != target or kind not in FIELDS:
            continue
        fields = result[kind] = {}
        for field in FIELDS[kind] + (WINDOWS if kind == 'relationship' else ()):
            window = field in WINDOWS
            view = card.get('lenses' if window else 'timeline', {}).get(field)
            if not view or view.get('blocked') or view.get('disputed'):
                continue
            # Only the consolidated current wording, never facts, evidence,
            # history, shortened UI previews, directory labels or supporting rows.
            values = [] if window else [
                {'tentative': group['value']} if group['tentative'] else group['value']
                for group in view['current']]
            approved = view.get('understanding', {}).get('approved')
            if approved and approved['id'] not in challenged:
                values.append({'tentative': approved['hypothesis']})
            if values:
                fields[field] = values
    if result.keys() != FIELDS.keys() or not any(result.values()):
        return None
    if len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()) > MAX_BYTES:
        return None  # Do not clip conditions, rank, or send a partial set.
    return result
