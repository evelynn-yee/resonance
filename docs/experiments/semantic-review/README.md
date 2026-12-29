# When does the same sentence mean something different?

**2026-12-28 · Synthetic review experiment.** We predicted that a language
model could recover implicit changes missed by [phrase matching](../episode-fidelity.md)
without turning quoted speech or routine work into evidence about the speaker.
The task was to select lines for **human review**, not to write a memory.

> Just sit with me until the kettle boils.

In one episode this answers a question about support on difficult days. In
another it's copy for a tea tin. The model selected the first and left the
second alone, including when they appeared in separate sessions.

## What happened

- **Workshop:** The model selected 15 of 15 target turns in 1,515 lines and
  flagged no others. The phrase detector selected 11, missed four and flagged
  three unrelated lines. The model picked up the implicit shift from checking
  every joint to entrusting the whole frame, at the start, middle and end.
  It also selected the intermediate turn about waiting by the door.
- **Six contrasts:** Across 12 two-line episodes the model selected all six
  personal uses and no other lines. The phrase detector missed all six and
  flagged two setup lines. Targets had identical wording across each pair;
  only the preceding line differed.
- **Repeat control:** A model seeing both uses at once might solve the puzzle
  by matching duplicate sentences. After the first results, we separated the
  two uses into different fresh sessions, three personal and three non-personal
  in each. All 12 selections/abstentions still matched. These are the same
  cases, not new evidence about generalization.

## Method and replay

Four separate blind OpenClaw sessions of `openai/gpt-6.3-astra`, one response
per packet. We supplied the task and unlabelled synthetic text only, not the
key or earlier results. Each session was asked to read its packet and answer
with IDs. The first two packets were fixed before inference, as were the
scoring keys. The [generator and scorer](../../../apps/observatory/tests/semantic_review.py)
preserve within-episode order and shuffle episodes with seed 417. The scorer
rejects missing episodes, repeated keys and invalid selections. A correct
abstention is an empty list. The JSON files here record the returned IDs.

Reproduce scores locally from the repository root without model access:

```sh
cd apps/observatory
for test in workshop pairs split-a split-b; do
  PYTHONPATH=. .venv/bin/python -B tests/semantic_review.py "$test" \
    "../../docs/experiments/semantic-review/$test.json"
done
```

Omit the JSON argument to print the corresponding blind input. The script
never contacts a provider. A new inference run requires separate approval.

## What this does not show

The examples are small and deliberately clear. The original 15 targets
include repeated placements, not 15 independent stories. The review prompt
names the categories and warns about quotations. This is one model family,
with author-defined labels and no independent human agreement check. Finding
the right line does not demonstrate understanding of its exceptions, consent
to retain it, or reliable recognition in noisy conversations. In particular,
the line ID alone loses the context that disambiguated the tea tin. Keep its
supporting context available to a reviewer within the authorized episode.
