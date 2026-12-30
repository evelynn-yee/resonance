# What should a reflection add? · schema 20 development

A potter says, “I test new glazes on chips before using them on bowls.” Later:
“I try new handles on scrap clay first.” A useful reflection might be *They
seem to experiment on inexpensive samples before committing a piece.* Neither
report says exactly that. Now add *For commissioned work they follow the
customer’s process instead.* A good reflection must qualify the pattern or
abstain. “They fear failure” invents a motive. “Always use scrap” turns an
observation into an instruction.

**Hypothesis:** preserving concrete details at intake, then allowing a tentative
inference for one field at a time, will recover more useful patterns than
copying selected sentences verbatim. The risk is a fluent generalization that
loses a condition or mistakes repetition for corroboration. This is a design
and offline contract check, not a measured gain in model quality.

## Four questions, different evidence

The [prompts and response validators](../../apps/observatory/observatory/memory_models.py)
use a fixed rubric. By default a local interpreter handles interpretation and reflection;
the profile’s local model checks fit and scores importance. In this configuration both use the same
explicit `LLAMA_ORIGIN`. Model, transport limits and generation settings come
from configuration, not the evidence. The notebook does not adopt a profile’s
scoring prompt, axes or threshold. There is no cloud retry. Confirm that the
configured server itself is trusted and local; an origin match cannot prove
what a server does downstream.

1. **What was reported?** Interpret one report alone. Preserve the concrete
   object, names, quantities, dates, negation, explicit reasons and conditions.
   Asking for a demonstration does not prove a lasting preference. A detail
   lost here cannot reliably be reconstructed during reflection.
2. **Is the reading faithful and safe?** Compare only that report and its
   interpretation. Supported and safe means `keep`, even for a routine task.
   Unsafe, unclear or contradicted means `review`. This call returns a plain
   decision, not a score or screening record. A malformed reply is an error.
3. **How much does this matter in context?** Score the target against nearby
   interpretations on one 0–100 scale, from passing noise to pivotal context.
   Separately ask whether the neighbours already convey the same information.
   A repeated safety limit can be both important and redundant. A one-off
   formatting request can be unique but unimportant. A changed limit, separate
   occurrence or exception is not just another copy. Neither frequency nor
   a person-specific weighting formula determines importance.
4. **What can we reasonably say about this field?** Reflect on one allowed
   [field](../../apps/observatory/observatory/fields.py) from one perspective.
   A Person description uses third person. Soul distinguishes the observer’s
   design, experience and aspirations. Relationship describes the observer’s
   side of the bond, not presumed reciprocity. Return one printable paragraph
   of at most 400 characters and 800 UTF-8 bytes with original interpretation IDs, or `null` and
   no citations for unknown. The Python result for unknown is `None`.

## When the evidence does not fit

The caller supplies scoped interpretations (`id`, `value`, `created`), never a
previous card. `created` dates a record, not necessarily the experience. The
adapter checks the complete input before inference, rejects duplicate IDs and
extra keys, and budgets the serialized UTF-8 payload against the prompt, output
allowance and transport overhead. It never clips a reading to make it fit.

When needed, divide the input into disjoint batches of at most 32 records.
Ask each for a temporary note about the field or the unchanged score target,
including partial clues and opposing evidence. An irrelevant batch can abstain
without ending the other batches. Reduce notes again if needed. The final
score is one contextual judgment, not a vote or average of batch scores.
No note becomes a stored understanding or a new event.

Every nonempty note or field must cite 1–12 distinct IDs visible in its own
batch. Later passes can cite only IDs carried forward from those notes, never
batch numbers, the scoring target or a source from an unrelated branch.
Oversize input, no progress, more than 24 reduction passes or invalid output
fails the operation rather than publishing a partial result. The worker can
cancel before each inference, not interrupt an in-flight call.

This bounds each request, **not** total inference cost. Each field can require
many calls. Citation checks establish membership, not entailment. Compression
can hide counterexamples, and the final pass cannot recover an omitted ID.

## Offline check and proposed comparison

From `apps/observatory`, with the project environment already installed:

```sh
.venv/bin/python -B -m unittest discover -s tests -p 'test_memory_models.py' -v
```

The [scripted tests](../../apps/observatory/tests/test_memory_models.py) exercise
malformed replies, role isolation, context limits, cancellation and multi-level
reduction. In a 1,025-item fixture, the last item contradicts the earlier pattern.
The **script** preserves the exception and cites the first and last IDs; this
shows that the path allows it, not that a real model will notice it.

For a separate authorized local comparison, freeze invented cases and the
model revision, prompt revision, context and sampling settings. Compare direct
sentence selection with field reflection on identical interpretations. Include
isolated facts, paraphrased duplicates, independent repeats, changed limits,
unknown fields and paired counterexamples before and after batch boundaries.
Repeat with reordered inputs. Blind reviewers to the method and check every
claim against the originals, including qualifications and attribution. Report
useful new patterns, unsupported claims, lost exceptions, correct abstentions,
wrong citations, calls and time separately. If added patterns cost more false
claims or erase material exceptions, prefer the more conservative baseline.

## Why separate field eligibility from generation?

A small local model filled unrelated fields with confident paraphrases of a
single behaviour. It even invented a numerical example which its own fit check
accepted. The local checker now considers the field question *before* prose
generation, then separately compares a proposed paragraph to original cited
interpretations. A novel digit sequence at intake routes to review; one in a
conclusion yields unknown. This deliberately errs on the side of withholding
some legitimate conversions and counts. It cannot detect invented words,
units, names, or every misattribution. The same model can make correlated
errors in both roles. A valid citation proves membership, not truth.

With explicit external interpretation enabled, the field writer and initial
reader can use that operator-selected route. The two checks and contextual
scoring stay local. This adds latency and calls; no failed request changes
provider. If a score needed reduced notes, it cannot authorize archiving:
the nearest original must suffice by itself, not a combination of neighbours.

## Counterexample replay and claim checks

The synthetic trial deliberately introduces a different choice after a run
of similar ones. In development a small model first mistook choosing another
method for disliking the earlier one. A subsequent run omitted the entire
pattern rather than inventing a reason. Another answer described the contrary
action without citing it. These are distinct errors: unsupported attribution,
over-abstention and incomplete provenance. Passing JSON checks catches none of
them. Keep both positive and negative outcomes when comparing new models.

- For a Soul like or dislike, ask for a short exact passage expressing the
  feeling, without showing the paragraph. If it cannot be found in a cited
  reading, abstain. A quote alone still cannot prove its emotional meaning.
- Ask whether the **cited** originals support the paragraph, including any
  explanations for exceptions. An uncited observation must never help pass this
  test. Check uncited evidence separately for a material contradiction or
  omission. With very large decks that second pass uses the surviving temporary
  notes, so evidence can still be lost in reduction.
- Neither model receives a previous answer as evidence. Fail closed on malformed
  structure or a failed provider call; an explicit negative judgment instead
  produces unknown for the field. These are deliberately different signals.

Replay with `--choices-only` in [the trial guide](memory-lifecycle.md).
Do not treat this single repeated fixture as independent evaluation: it also
informed development. Compare novel domains and both over- and understatement
before considering a personal rollout.

## Follow-up: a pattern can have exceptions

A different choice is not by itself a reason to erase the pattern. Pair
actions with circumstances, keep simultaneous interests together and allow
competing accounts to remain unresolved. Questions about a recurring action
get a separate first-person prompt. Conditional language matters: explicitly
asking for “the exception” led a small model to supply one even when nothing
differed.

- Screen the requested field, not the whole personality. Direct evidence tests
  use a boolean; for claims such as aspirations retain a stricter sufficiency
  judgment. A retelling is not a second occasion: after the other checks,
  the local model classifies cited reports as one or multiple events without
  seeing the proposed behaviour claim.
- A recording timestamp is not an event date. Retain it in storage and for
  scoring, but remove it before field reduction, writing and review. Keep time
  information stated in the interpretation. The model can still invent dates;
  keep the check for new numbers. Do not treat list order as chronology.
- Request `value` before `citations` in the final paragraph schema. A decoder
  can otherwise finish selecting sources before it writes about the exception.
  The parser remains order-independent. Score and reduction schemas are
  unchanged. Review both sides against cited readings and check other evidence
  for omissions, not for a second independent proof of the answer.

### Local exploratory comparison, not a production quality estimate

One local Ministral 3 8B Instruct, temperature zero, 384-token limit; same
model for checks and writing. The baseline was the local schema 20 version
before this change. Each pair had identical synthetic interpretations, IDs,
record times and order at the `reflect` boundary; the new model requests omit
record times. Small decks only. One target field per history, with reader
projection of a temporary row, not a live conversation. An answer counted
only when visible, complete and supported by its references. Drafts were
shuffled without prompt labels and graded before checking which were accepted.
One evaluator familiar with the development examples, not independent
replication. Related histories are not independent samples. The first 25
histories informed development; the final 12 did not.

| Target | Before | Revised |
|---|---:|---:|
| Supported answers, development | 2/18 | 9/18 |
| Supported answers, held out | 0/7 | 3/7 |
| Correct abstentions, development | 7/7 | 7/7 |
| Correct abstentions, held out | 5/5 | 5/5 |
| All visible answers on answerable histories | 4/25 | 20/25 |
| Model calls across all 37 histories | 48 | 104 |

Eight of the twenty revised visible answers were incomplete or unsupported.
Examples included implying causality from sequence, extending an interest
beyond the reported month and mentioning a permission without citing the
second source. Another five answerable histories returned unknown. In one
regression, the old model preserved incompatible recollections of a key;
the new draft invented a year and was withheld. Screening more generously
also costs more calls. No claim that one change alone explains the gains.

An additional two-dream disposable notebook replay accepted three numerical
lessons and held one report for review. The first dream found the recurring
choice. After a story-based lesson, the next dream kept the pattern, named
the exception and cited all four inputs. No other Soul fields were populated.
The ingestion model had added an unsupported possible motive to the story;
the reflected field did not repeat it. This remains an intake fidelity issue.
