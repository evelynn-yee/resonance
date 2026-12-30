# Can fewer search results preserve the same evidence?

**Hypothesis.** If compaction changes only the search index, the same observations
and scripted decisions should produce identical cards, including their citations
and inputs. A rare exception should remain searchable even when it has the same
embedding as a routine observation.

## Offline replay · schema 20

From `apps/observatory`, using the app's Python 3.13 environment:

```sh
PYTHONPATH=tests .venv/bin/python -B -m unittest -v test_compaction
```

`Replay` creates two disposable spaces with the same twelve invented reports.
Each perspective gets four: an exception, two copies and an original about
paper birds. The fixture deliberately maps **all** of them to the same vector.
A scripted scorer marks only the copies redundant. The real worker, scheduled
dream, card storage and index triggers run in both spaces. Only one opts into
compaction (trigger 8, target 3, minimum age zero).

| After two dreams | Off | On |
| --- | ---: | ---: |
| Searchable interpretations | 12 | 6 |
| Representatives with archived members | 0 | 3 |
| Searchable exceptions | 3 | 3 |
| Current cards | 3 | 3 |
| Inputs per card | 4 | 4 |

The complete card bodies matched, and the second dream needed no new revision.
The target of three was **not reached**: no exception was eligible to hide. A
forced third scoring pass in the compacted space marked nothing redundant. It
restored all six copies without revising any card.

## Why these rules?

- Keep one **original interpretation** visible, not a generated substitute. The
  archive link is not a citation. It changes neither the evidence available at
  the next dream nor the dependencies a withdrawal must invalidate.
- Proximity is not equivalence. Require explicit redundancy, then check the
  nearest neighbour itself against the stored vectors (matching model, revision
  and dimensions, normalized dot product at least 0.80). The broader scoring
  neighbourhood can include weak matches. Never follow a chain, group across
  subjects or perspectives, or hide the only interpretation in a scope.
- Preserve corrections, pins, recent reports and scores of 60 or higher. Never
  hide a more salient reading behind a less salient one. Among eligible readings
  consider lower scores first, then older reports. These are conservative trial
  thresholds, not calibrated probabilities.
- Start only **above** the trigger. Continue across dreams until the target is
  reached. Check up to 256 candidates and add at most 128 links per dream, with
  at most 20 members behind one representative. A weak candidate window or too
  few safe matches can stall reduction. Recheck **all existing links** even when
  below target or disabled. A stale link reopens for at least that pass.
- Pinning an archived reading brings just that reading back. Retiring a
  representative releases its members immediately. Restore removes all links
  and turns compaction off; disabling alone stops new links.

## What this cannot establish

The scorer sees a neighbourhood, not a proof that the nearest item conveys
all details. A mislabelled exception can still be hidden. A linked query must
match the representative before it can recover up to two matching archived
interpretations; a word unique to a hidden detail may not find it. The owner
can inspect archived readings directly. This replay measures index membership
and evidence preservation, not answer quality, disk savings, latency or real
model judgement. No live records, providers or network calls were used.
