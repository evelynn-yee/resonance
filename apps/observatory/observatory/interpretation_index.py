"""Explicit owner-side indexing. The linked reader never writes or embeds source material."""
import hashlib
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import sqlite_vec

from . import library, semantic, spaces, understanding
from .processor import now
from .storage import Store


@dataclass(frozen=True)
class Interpretation:
    id: int
    kind: str
    field: str
    text: str
    context: str

    @property
    def digest(self):
        return hashlib.sha256(self.text.encode()).hexdigest()

    def projection(self):
        return dict(kind=self.kind, field=self.field, value=self.text, basis='interpretation')


def eligible(db, observer, subject=None):
    if spaces.agent_id(db) != observer:
        return []
    challenged = {r[0] for r in db.execute('''SELECT prior FROM reconsiderations
                 WHERE resolved IS NULL AND verdict != 'consistent' ''')}
    data = understanding.attach(db, library.snapshot(db))
    rows = []
    for card in data['cards']:
        if card['observer'] != observer or card['kind'] not in ('person', 'relationship'):
            continue
        if subject is not None and card['subject'] != subject:
            continue
        for field, view in (card['timeline'] | card.get('lenses', {})).items():
            info = view.get('understanding')
            if not info or view.get('disputed') or field in ('aliases', 'uncertainties'):
                continue
            row = info['approved']
            if not row or row['id'] in challenged or len(row['hypothesis'].encode()) > 800:
                continue
            rows.append(Interpretation(row['id'], card['kind'], field, row['hypothesis'], info['context']))
    return sorted(rows, key=lambda r: r.id)


def revision(model):
    return os.getenv('OBSERVATORY_EMBED_REVISION') or model.profile.model


def rebuild(store, model):
    """One whole agent space. No model call under a transaction; reject concurrent edits."""
    name, rev = model.profile.model, revision(model)
    with store.connection() as db:
        db.execute('BEGIN')
        observer = spaces.agent_id(db)
        rows = eligible(db, observer)
    entries = []
    for i in range(0, len(rows), 8):
        batch = rows[i:i+8]
        vectors = model.embed([row.text for row in batch])
        for row, vector in zip(batch, vectors, strict=True):
            entries.append((row.id, name, rev, row.digest, len(vector), sqlite_vec.serialize_float32(vector), now()))
    if len({entry[4] for entry in entries}) > 1:
        raise ValueError('Inconsistent vector dimensions')
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if eligible(db, observer) != rows:
            raise ValueError('Interpretations changed; refresh the index again')
        db.execute('DELETE FROM interpretation_vectors')
        db.executemany('INSERT INTO interpretation_vectors VALUES(?,?,?,?,?,?,?)', entries)
    return len(entries)


def nearest(db, rows, model, vector):
    # Score only this partner's live IDs, not a global top-k filtered afterwards.
    try:
        db.enable_load_extension(True)
        try:
            sqlite_vec.load(db)
        finally:
            db.enable_load_extension(False)
        q = sqlite_vec.serialize_float32(vector)
        scores = []
        for row in rows:
            hit = db.execute('''SELECT 1 - vec_distance_cosine(embedding, ?) FROM interpretation_vectors
                WHERE interpretation=? AND model=? AND revision=? AND digest=? AND dimensions=?''',
                (q, row.id, model.profile.model, revision(model), row.digest, len(vector))).fetchone()
            if not hit or hit[0] is None:
                return None  # never rank an incomplete or stale set
            scores.append((hit[0], row.id, row))
        scores.sort(reverse=True)
        if scores and scores[0][0] >= .56 and (len(scores) == 1 or scores[0][0] - scores[1][0] >= .055):
            return scores[0][2]
    except (sqlite3.Error, AttributeError, OSError):
        return None


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Rebuild one existing agent space’s interpretation index')
    parser.add_argument('space')
    args = parser.parse_args()
    root = Store(Path(os.environ['OBSERVATORY_CONFIG']), Path(os.environ['OBSERVATORY_DATA']))
    model = semantic.configured()
    if not model:
        parser.error('Configure a local embedding service first')
    print('Indexed interpretations:', rebuild(spaces.lookup(root, args.space), model))
