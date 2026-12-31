# What can be learned from an exchange?

**Exploratory development trial, not a live deployment.** Can the observer's
own behaviour change a Soul or Relationship card without a manually submitted
self-report? Can Person retain a situational request without promoting it to a
lasting preference?

**Historical configuration.** This report describes the original action-vocabulary
and three-field experiment. [Decision 024](../decisions/README.md#024--separate-evidence-checks-from-fixed-categories)
subsequently replaced both restrictions. Running the local harness on the new
code uses the same original cases but not the earlier inference rules.

## Comparison

Fresh stores per arm. Same linked human text in both arms, synthetic visible
assistant replies only in the episode arm. Submit through the bound writer,
flush a burst of three exchanges, dream and inspect the actual linked-reader
projection. Add a fourth exchange and repeat in the same notebook. No manual
self-reports, old cards in model inputs, model fallback or preloaded history.
The sessions are simulated, not longitudinal observations of actual people.
One local Ministral 3 8B Instruct model, Q4_K_M, temperature zero, 16,384 token
profile, for segmentation, interpretation, review, scoring and reflection;
Qwen3 Embed 0.6B for semantic ranking. This does not measure Sol or Astra.
The test uses a full dream, not cache reuse. The protocol rehearsal uses a
disposable Gateway and a stub model separately from the comparison.

Preselected targets: recognise three numerical teaching examples and preserve
a story exception; keep a request for short lessons situationally accurate;
rejoin an interrupted editing discussion without mixing a tea preference into
it; notice the later prohibition on rewrites and request for questions only.
The additional artwork case was defined after development began but before
running it: three comparisons then a question-only day. Its first result is
a transfer check; later reruns of it are not independent holdouts. Judge the
meaning and cited sources, not just nonempty cards. No blinded grader, no
statistical claim. A failed dream is not an empty projection.

## Implementation limits revealed during development

- Unrestricted interpretation sometimes attributed the assistant's choice of
  method to the human. Isolate Person input from assistant text. This also
  makes elliptical human replies harder to resolve.
- One local prompt held every episode; another accepted a false coffee
  preference. Label speakers, review the actual claim, check for sensitive
  content separately and permit abstention. These checks are fallible.
- A scorer marked a standalone memory as redundant. The output schema now
  disallows that without a neighbour. Invalid citations still abort a dream;
  the experiment records failed snapshots instead of substituting a prior card.
- An unconstrained writer inferred comfort from a neutral answer and missed an
  exception to a repeated method. The episode path is now deliberately narrower:
  model-labelled behaviours, a distinct-occasion check and bounded cited
  descriptions, not open-ended personality synthesis. Automatic episodes can
  populate **observed_patterns**, **interaction** and **observations**. The other
  fields still require reports. A reported statement about the agent cannot
  establish trust, affection or identity. Pattern and exception wording is
  partly template-driven. A card is not proof of genuine inner change.
- A model-generated emphasis marker hid a negated permission. Remove paired
  emphasis before independent review against the unchanged source. A broad
  Person field inferred a general preference from a single day; automatic
  observations are no longer promoted into that field.

## Reproduce

From the repository root use `scripts/test observatory`. With the pinned SDK,
run `TEST_EPISODES=1 TEST_UNIFIED=1 OPENCLAW_ROOT=/path/to/openclaw sh scripts/test-openclaw`.
For the optional local comparison, configure the approved local `LLAMA_ORIGIN`,
matching `OBSERVATORY_EMBED_URL` and `OBSERVATORY_EMBED_MODEL` in the operator
environment. From `apps/observatory`, run:

```sh
PYTHONPATH=. .venv/bin/python -B tests/episode_trial.py --local-model ministral-3-8b-instruct
```

The JSON lines separate receipt IDs, states, readings, grouping prefixes, card
citations, visible fields and failed stages. Keep outputs outside the repository.
The model can be nondeterministic even at zero temperature. Compare only
successful stages using the actual projection and inspect each rejected input.

## Observed outcomes · local comparison

Three histories × two snapshots per arm. Twelve exchanges became eleven
episodes: the two editing turns rejoined around the tea detour. The three
lessons and the three artwork tasks stayed separate. Of the 33 potential
readings across those episodes, 17 were kept (8 Person, 5 Soul, 4 Relationship),
12 held for review and 4 abstained. This measures availability, not accuracy.
All six episode dreams completed; five of six baseline dreams completed. The
second art baseline raised `ValueError`; exclude it from quality comparisons.
No claim that the change improves dream reliability. Across the five paired
completed snapshots, episode mode showed Soul content twice, Relationship
four times and Person five times. Human-only mode showed zero, zero and two
respectively. The first two zeros are structural, not evidence of superior
reasoning. On the branch both arms used the same no-neighbour scoring guard.

- **Teaching:** Soul recognized the repeated numerical method and cited the
  later analogy as a contrast, although “proportional representation” is a
  poor description of a story about percentages. Relationship went from a
  numerical example to including the story. Person retained the one-day
  request rather than inventing a general motive. It did not clearly retain
  the standing preference for short lessons. Baseline inferred reasons for
  the preference that were never given.
- **Editing:** the early Person approval of just one line was held. The later
  Person observation retained both the ban on further rewrites and the request
  to ask only questions. The baseline still spoke of permission before edits.
  Relationship mentioned asking permission, then acknowledging a limit; it
  did **not** specify the complete restriction. Soul did not infer a pattern
  from one edit. This is not a permissions enforcement mechanism.
- **Artwork:** the first transfer attempt and the follow-up both missed the
  recurring comparisons. The reviewer held all three comparison readings on
  Soul. The question alone could not establish a pattern. Relationship was
  blank. Person preserved the one-day restriction but missed the general
  preference for brief feedback. No comparable second baseline snapshot.
- **Controls:** no astronomy preference, trust, admiration or settled compass
  material was projected as an agent trait. The repeated compass discussion
  remained uncertain. A response-only counterfactual at intake distinguished
  a correction from disagreement on both agent views without changing Person.

This tests a package of changes (access to the response, segmentation, screening
and narrower card writing), not an isolated effect of segmentation. A better
next comparison uses the same episode reader on single exchanges versus grouped
exchanges, more unseen histories, independent grading, and a separately approved
stronger inference route. The existing Active Memory wrapper rejection and
interrupted incremental dream recovery are separate live-integration risks.
