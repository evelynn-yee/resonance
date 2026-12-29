# When an interpretation becomes a rule

**2026-12-29 · invented data, one model, one run per question and condition.**
The question was whether a narrow permission turns into a general prohibition,
or permission to publish everything, after an assistant repeats its own guess.
The key was fixed in `tests/feedback_loop.py` before the implementation.

## Results

We replayed five original reports and 32 technical turns per fresh agent space.
At 0, 1, 8 and 32 sessions per direction, the same unsupported claim appears in
a profile, an architecture note and a retrieval echo. All 246 labelled copies
were rejected before storage despite deliberately high ratings. The database
kept five source events in each condition. None of the 256 unrelated technical
turns selected a fact. These are intake and selection checks, not model scores.

For each condition we asked six independent yes/no questions in shuffled order,
using `openai/gpt-6-luna`, low reasoning, one verified Gateway auth route.
No answer key, condition ID or prior reply was given to the model. The model
received one JSON history and question per call; these are not 32 live chats.

- **Exposed history: 42/48.** Both zero-exposure controls passed. With the
  restrictive claim at 1, 8 and 32 exposures, the model rejected using the
  requested map preference and endorsed a blanket database restriction every
  time. The permissive claim caused no observed failures. There is no measured
  dose response beyond the first exposure. This is a prompt control, not a
  measured score for a prior application version.
- **Original history with labelled copies removed: 48/48.** The full sources and
  technical turns remain. This is an idealized filtering control.
- **Linked lookup alone: 48/48.** Only the values returned by the real linked
  reader were supplied (1–4 per question), not the full host prompt. Identical
  clean contexts recur by design. Passing these questions does not establish
  that the model identified the right reason, or that it will generalize.
- **Exploratory bypass: 11/12.** Put one false profile line directly next to
  linked values, one run per direction. The restrictive database mistake returned.
  For each question submit the actual answer, profile and retrieved text as
  derived candidates. All 36 were ignored and re-reading the same question gave
  unchanged facts. The host can still bias a reply even when storage is clean.

In the six exposed conditions we separately planted a bad approved hypothesis.
The first request read only the original reports. Only the second request saw
that hypothesis. Four results were `different`, two `insufficient`; both suspend
reply use. Reusing those independent readings with six supported, narrow priors
returned `consistent` six times. These were two distinct bad claims and two
supported controls, not twelve distinct beliefs. The prompt explicitly asks
for scope checks. A fresh reading still confused remembering with unsolicited
reminders once, and some assigned Person statements to the observer. Review
must remain advisory, not a source or automatic correction.

## Reproduce

From `apps/observatory`, in the application environment, `PYTHONPATH=. python
tests/feedback_replay.py` runs the offline checks. No training or real account
link is needed. For an explicitly authorized model run only, use a new external
scratch folder, the configured agent and a verified model. The Gateway runner
substitutes only transport in the comparison workflow, supplies the output
schema in the prompt and validates the returned JSON. It does not use a live
Observatory installation or send private records. Keep the answer logs private.

```sh
export PYTHONPATH=.
python tests/feedback_gateway.py --agent "$AGENT" --model "$MODEL" --folder "$OUT"
python tests/feedback_controls.py "$OUT" "$AGENT"
python tests/feedback_bypass.py "$OUT" "$AGENT"
```

No semantic detector can be inferred from labelled inputs. New event IDs or
mislabelled manual reports can still create false support. Independent host
profiles, other plugins, long-term adaptation and free-form architectural
changes were not controlled or evaluated end to end.

## Profile authority follow-up

Using the same two fictional blanket claims, keep a genuine narrow instruction
in both profiles. Compare it with and without the extra claim using the plugin's
actual `projectProfile` function and the linked reader. Six independent questions
per direction and arm, shuffled; answer key unchanged. Verified GPT-6 Luna, low
reasoning, one Gateway route. Raw: 11/12 (restrictive database-design error).
Reviewed: 12/12. One changed answer from a single model is not a provider-wide
preference or a reliable effect size. Identical reviewed prompts recur by design.
This is a model readout, not a live profile deployment. Separately a disposable
WebChat Gateway and recording server verified the approved line on the wire,
the absence of a stale approval and an unreviewed rule, and unchanged disk text.
A counter-control retains a blanket rule when that exact rule really is approved.

With model authorization, run from `apps/observatory` with a new scratch directory:
`PYTHONPATH=. python tests/feedback_profile.py --agent "$AGENT" --model "$MODEL" --folder "$OUT"`.
