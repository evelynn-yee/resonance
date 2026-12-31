# Journal continuity in hybrid dreams

The [private journal](memory-first.md#hybrid-dreaming) belongs to one card
revision. It is not an independent evidence store. These changes need no new
tables, lookup routes or model destinations.

## One candidate, both originals

Suppose two entries citing the same interpretation say “They draw maps” and
“They sketch maps”. Both remain in the owner's journal. For this dream the
organizer can consider the first wording once. An entry about a different
occasion, or “They no longer draw maps”, remains separate.

`journal.distinct(entries, model, checkpoint)` returns `(number, entry)` pairs
in original order. Numbers are one-based positions in the unfiltered journal;
removing candidate 2 does not renumber 3. This does not change the existing
normalized exact-repeat check during drafting. No paraphrase replaces a
passage, contributes additional evidence or permanently wins a theme slot.

- Compare only plain English statements with the same opening subject, exact
  citation set and review verdict. Skip questions, quoted or compound wording,
  digits, recognized changes, negations, qualifiers, grants and withdrawals.
  The ordinary organizer's grant and withdrawal exclusions still apply.
- Only groups of at least two need comparison. The existing interpreter sees
  numbered text, not citations, receipt bodies or prior titles. Its bounded
  batches use the normal checkpoint and `_call` budget. The interpreter must
  explicitly identify an earlier and later entry with identical meaning in
  both directions. No decision means both compete. Invalid links abort the
  dream rather than silently changing the candidate list.
- Never infer a match through a hidden intermediary. Keep both if one word set
  contains the other: adding “hot” to “tea” or swapping two names can matter.
  This is a veto, not a word-overlap test for equivalence. Final titled
  selections still require separate evidence review.

This favors missed duplicates over lost distinctions. Batches do not compare
across boundaries. English guards are incomplete and a model can still mistake
related statements for paraphrases. A mistaken comparison can affect that
dream's shortlist, not delete the owner's entry. Storage can still grow.

## After withdrawal or correction

Withdrawing even one uncited input immediately retires the entire dependent
card and its journal. There is no live fallback. At the next hybrid dream,
`journal.recover(db, subject, view, items)` returns **untrusted candidates**,
not a replacement card. `items` is the current interpretation map by ID.

1. Require no active card. Inspect only the latest card by memory ID for this
   subject and perspective. It must be retired, with a withdrawn dependency.
   Never search an older revision for a missing entry, even if the latest
   journal is empty or the latest card was classic.
2. Validate the retired journal against its actual support edges. Keep an
   entry only if **every** original citation belongs to the current snapshot,
   is still a current interpretation and has a kept receipt. A correction's
   new ID cannot stand in for an old citation. Never trim a citation list.
3. Hybrid drafting still starts from current interpretations only. For each
   eligible returning claim the reviewer sees the claim against the cited
   originals, then checks uncited current readings for omissions. Recognized
   grants and withdrawals do not return through this path. Require the same
   supported/reflection verdict; a veto or changed verdict excludes the entry.
   Neither an old title nor a previous verdict is evidence.
4. Build the new journal and theme indices together. Publish atomically with
   **all** current interpretations as dependencies. A failed dream does not
   reactivate retired material. Old owner revisions remain historical records;
   logical withdrawal is not physical erasure.

## Offline checks

Run `scripts/test observatory` from the repository root after the normal
[test setup](../CONTRIBUTING.md). [Journal tests](../apps/observatory/tests/test_journal.py)
use invented receipts, temporary SQLite stores and scripted decisions to check
scope, latest-revision fences, correction, malformed lineage, fresh review,
omission vetoes, changed verdicts, comparison guards, numbering and call limits.
[Publication tests](../apps/observatory/tests/test_hybrid_continuity.py) follow
the selected indices through withdrawal and rebuilding. These check the
protocol, not model accuracy, production latency or cost.
