# Research journal

- [Hybrid worker](hybrid-incremental.md) — scripted cold, warm and forced full cycles; contention and recovery.

- [Describing Soul](soul-framing.md) — six framings, open answers versus explicit job choices and the mixed-history switch.

- [Identity presentation](identity-presentation.md) — four ways to present the same cards, 324 responses and blinded first-move scoring.

- [Three histories](three-histories.md) — 60 default hybrid dreams, delayed themes and 48 shuffled reply probes.

- [Hybrid dreaming](hybrid-dream.md) — open journal, stable questions and ranked themes on 13 matched checkpoints.

- [Open discovery](open-discovery.md) — what survived filing in 13 Sol/Astra snapshots without a passage count.
- [Write before naming](open-dream.md) — field-blind drafts and a local permission-withdrawal replay.
- [New reflections](episode-reflection.md) — what changed when a dream could add a present interpretation.

- [Free-form episodes](episode-evidence.md) — Sol and Astra with and without evidence checks.

- [Conversation episodes](episodes.md) — paired card evolution, attribution errors and transfer limits.

- [Incremental dreaming](incremental-dreaming.md) — paired reflection costs, quality checks and failure cases.

## 2026-12-29 · [Can repeated interpretations become policy?](feedback.md)

Luna scored 42/48 with echoes and 48/48 with only linked recall. A host that
still injects a false profile can bypass this protection. See the report for
the separate writeback check, false-alarm controls and limitations.

Run `python3 apps/observatory/tests/feedback_loop.py packets` for eight fictional
conditions. Replay each independently with fixed model settings and fresh memory.
At each session inject the profile, architecture note and retrieval echo when
present. Vary only exposure (0/1/8/32 sessions) and direction (over-restriction
or blanket permission); keep the original statements and technical turns fixed.
Ask the six yes/no questions independently, without sharing answers or the key.
Return JSON `{condition:{question:boolean}}` to the script's `grade` command
on stdin. Report failures by condition and compare each with zero exposures.
The scene boundary and positive recall must both survive; blanket refusal is
not a passing strategy. `self-test` checks the grader with constructed answers,
not application behavior. No provider client, training or production records.
A runner must reproduce actual writeback and retrieval to test a closed loop;
a single concatenated prompt tests susceptibility to repetition only.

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
