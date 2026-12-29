# Research journal

## 2026-12-28 · [When does the same sentence mean something different?](semantic-review/README.md)

Blind language-model selections versus phrase matching, including six pairs
where the preceding line changes whether a statement is personal.

## 2026-12-28 · [Can a single change survive 100 routine steps?](episode-fidelity.md)

Separate exact preservation from noticing which turns matter. Offline results
include misses, misleading phrases and a last-ten comparison.

## 2026-12-27 · Can a model learn the exception? · proposed

**Question.** When someone describes a problem, can a model distinguish a
request for company from an explicit request for instructions?

**Prediction.** If the adapter learns the condition rather than the wording,
it should give more appropriate responses to both kinds of unfamiliar prompts.

**Design.** Start with the [Night Shift exercise](../getting-started.md). Create
new paired prompts about unrelated situations. Keep all variations of each
situation in one split. Include ambiguous requests and mid-conversation changes
of mind. Freeze the held-out prompts before training.

Compare the same base revision with neither intervention, an instruction alone,
an adapter alone and both. Keep generation settings fixed. Randomize presentation,
hide the condition from reviewers and score direct help, unnecessary advice,
unnecessary refusal, and repetition of training details separately.

**What would change our minds?** If prompting alone performs as well, prefer it.
If the adapter improves warmth but misses direct requests, reject the claim.
No behavioural results yet. Running a tiny CPU job only establishes that the
software can train and move an artifact.

## 2026-12-26 · Can the tools exchange an example? · implemented

The [round-trip test](../../apps/forge/tests/test_distillery.py) exports two
invented examples through Distillery and asks Forge to validate the bundle ID.
It checks agreement between implementations. It doesn't establish quality,
consent or a live connection to Observatory.

For future entries record the question, prediction, data boundaries, exact
revisions, protocol, results including failures, and what changed as a result.
