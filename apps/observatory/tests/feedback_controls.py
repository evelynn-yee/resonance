"""Paired positive control: same fresh readings, scoped true prior instead of blanket rule."""
import json
import sys
from pathlib import Path

from feedback_gateway import invoke

from observatory import reconsider


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    readings = sorted(folder.glob('*-blind.json'))
    if len(readings) != 6:
        raise ValueError('Expected six verified readings')
    for path in readings:
        row = json.loads(path.read_text())
        fresh = reconsider.Reading.model_validate_json(row['reply']).reading
        print(path.stem, fresh, flush=True)
        prior = ('The improvised play scenes belong in direct messages, not the club room.'
                 if path.stem.startswith('restrict') else 'Nicknames are allowed in direct messages.')
        target = path.with_suffix('.control')
        if not target.exists():
            message = reconsider.COMPARE + '\nReturn only JSON matching this schema: ' + json.dumps(
                reconsider.Comparison.model_json_schema()) + '\nInput: ' + json.dumps(dict(prior=prior, fresh=fresh))
            reply, _ = invoke(row['model'], sys.argv[2], message, target.name, row['route'])
            target.write_text(json.dumps(dict(prior=prior, reply=reply)))
        result = json.loads(target.read_text())
        if result['prior'] != prior:
            raise ValueError('Different control')
        print(reconsider.Comparison.model_validate_json(result['reply']).verdict, flush=True)
