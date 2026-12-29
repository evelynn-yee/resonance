# Can a single change survive 100 routine steps?

**2026-12-28 · Offline rehearsal.** We predicted that grouping references to
unchanged messages would preserve early evidence that a last-ten window loses.
Would a simple phrase detector actually flag that evidence for review?

## What we tested

Each of four invented messages (a correction, an emotional disclosure, a shift
in trust and a conditional request with a safety exception) appeared at position
1, 51 or 101 among 100 panel checks. Three more 101-message cases covered a
relationship changing over three turns, routine work alone and three misleading
phrases in task chatter. The [fixtures and scoring keys](../../apps/observatory/tests/test_episode_fidelity.py)
count changes worth reviewing, not every useful workshop instruction.

The [rehearsal](../../apps/observatory/tests/episode_fidelity.py) gives the existing
`group` helper one fixed task and scope, unique source IDs and no correction
flags. It resolves the ordered references against the original in-memory text.
The comparison keeps just the last ten messages. Both use the same case-insensitive
phrase check on each visible message: “I meant”, “I feel”, “I trust you”,
“I don't trust you” or “only when”. The detector sees no IDs, positions,
case names or answer key. Expected IDs are held back for scoring per case.

## Observations

| Input | Exact ID + text | Exact targets | Flagged targets | Missed targets | False positives |
| --- | ---: | ---: | ---: | ---: | ---: |
| Grouped references | 1,515/1,515 | 15/15 | 11 | 4 | 3 |
| Last ten | 150/1,515 | 5/15 | 4 | 11 | 1 |

Full replay also matched the original order. The last-ten window excluded ten
targets before detection and missed one it could see. It dropped two decoys too,
so fewer false positives do not show better discrimination. Neither input
produced a flag on the all-routine case.

“I used to check every joint you made. Now I leave the whole frame to you.”
survived intact but went unflagged at **all three positions**. In the separate
progression, the detector caught explicit distrust and later trust but missed
the middle turn about waiting by the door. A burr felt along an edge, a quoted
engraving and a gauge condition all triggered false alarms.

This is a check of source availability and a deliberately weak review rule,
not an LLM evaluation or a live Observatory result. A hit does not establish
that a correction superseded an earlier belief or that an exception was
understood. Full replay needs access to every original; it is not a storage
saving or a retention recommendation. Repeated placements are not independent
stories, the keys are author-defined, and no topic boundaries were inferred.

## Reproduce

Base `97c79f44b4cc8081c6bb62e4e2756d6f45e481a37c1a8616dcc971a3b4a6b096`
plus the two linked test files, Python 3.13.5. From the repository root:

```sh
cd apps/observatory
.venv/bin/python -B -m unittest discover -s tests -p 'test_episode_fidelity.py' -v
```
