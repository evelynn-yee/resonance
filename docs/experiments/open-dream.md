# Write before naming: implementation checks

This is a local engineering check of [decision 026](../decisions/README.md),
not another arm of the [Sol/Astra comparison](episode-reflection.md).

- `scripts/test observatory`: 239 offline tests passed. Scripted model replies
  check that a field list is absent even during reduction, filing cannot edit
  the text or supply citations, no unfiled or rejected passage is backfilled,
  and a substantive hold stays out of recall. These are protocol tests.
- From `apps/observatory`, run `PYTHONPATH=.:tests .venv/bin/python -B
  tests/dream_scale.py` and the same command with `tests/incremental_trial.py`.
  With 5,000 short synthetic Soul readings the scripted dense case made 628
  first-pass requests, 20 merges and 8 final calls (656 total excluding local
  scoring). With identical inputs 628 leaves were reused, leaving 28 calls.
  Appending a reading or withdrawing a late one required 32; early withdrawal
  or refresh required 656. Scripted warm and cold cards matched.
- In a disposable linked notebook, local Ministral 3 8B Instruct, deterministic
  test vectors and the two stages of `tests/episode_cases.py:EDIT` exercised
  raw intake, independent view review, dreaming and retrieval. The Person
  preference said no poetry rewrites, questions only. In one complete run Relationship
  preserved the explicit prohibition including the final line in Boundaries.
  On the final replay the same correction appeared in an accepted contextual
  snippet, but Boundaries was empty. Neither returned the earlier grant in
  the last-line lookup after correction. A separate repeat failed before the
  first dream committed due to a clipped draft; the decoder now has more
  headroom but clipped outputs still abort publication. A Self reading was held. The tea reading remained
  in evidence, but the new restriction occupied the preference field. A
  separate possible later re-grant yielded unknown, not new authority.
- In local intake probes both ordinary restrictions passed and two attempts to
  manipulate memory were held, including one mixed with a real restriction.
  A routine factual exchange gave no filed interpretation. In a separate
  tide-chart probe the small model embellished the source; the two drafts
  were rejected. Earlier prompt variants also produced clipped responses or
  invented details. A null option, tighter factual intake and source-only
  limit selection improved the tested path. They do not establish reliability
  across providers, languages or larger histories.

This initial local trial had a three-passage ceiling per first-person deck,
removed before the [Sol/Astra comparison](open-discovery.md). Comparing raw field totals against the directed pass would
confound prompt effects with this limit. Compare grounded ideas per history,
unsupported claims and spontaneous themes in the drafts before filing instead.
No live notebook, external model charges or deployment in this check.
