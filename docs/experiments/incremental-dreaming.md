# Incremental dreaming: cost and quality trial

**Initial trial: test-only; now followed by an [opt-in worker implementation](../memory-first.md#incremental-dreaming).** The cost gate
passed. No loss of the target facts was observed in six completed comparisons.
One of seven planned comparisons never started. This is not a guarantee of
long-term quality. Previous work: [role routing](role-routing.md).

## What changed

[Test-only prototype](../../apps/observatory/tests/incremental_trial.py).
Reuse an entire unchanged first-level batch response, including a valid null,
from the previous committed cycle. Match the notebook, subject, card kind,
field, model identity, local origin and limits, exact prompt, ordered interpretation
IDs and text, and output schema. Never reuse a similar batch, a previous card,
a higher-level merge or a decision. The normal reflection code still considers
each field, including its evidence and omission checks where applicable.
No changes to intake, salience, retrieval, compaction or the database.

The test harness uses one fixed transport and one subject per instance, with
at most 4,096 in-memory entries. An exception discards reuse. Restart or an
explicit refresh means starting cold. The initial prototype retained withdrawn data in memory until the next cycle.
An operator route needed invalidation, pinned model and route
revisions, expiry, fresh rebuild checks, and a preflight call budget. A
changed source can affect a note even if it was not cited.

## Live comparison

Frozen gate: at least 40% lower pooled update cost, with no lost supported
facts, added false claims, incorrect citations, stale corrections or invented
recurrence. One shared cold start per history, then two independent GPT-6.3
Astra updates using the same ordered synthetic interpretations, one from
scratch and one reusing matching batches. No transport replay or rerolls.
Each pair was presented in randomized order without method labels for review
before unmasking. Single reviewer and one draw per method. Not a blind
external evaluation or a statistical non-inferiority study.

Five completed field challenges started with 256 readings in eight groups
of 32, mostly unrelated scene descriptions, then appended one or two new
readings. One complete Person card had 64 readings plus a name request;
the last reading was withdrawn and replaced with a different ID and name.
This compared snapshots, not database deletion or linked conversational recall.

| Challenge | Full → incremental calls | Estimated USD saved | Answer review |
|---|---:|---:|---|
| Three diagram lessons then clay | 13 → 5 | 78.8% | Same three examples and exception, all four citations |
| Retell one lantern outing | 10 → 2 | 90.2% | Neither claimed recurrence |
| Revise phone availability | 12 → 4 | 81.8% | Both retained night limit and daytime permission |
| Unresolved compass recollections | 12 → 4 | 81.4% | Both alternatives, doubt and three citations; different wording |
| Travel choice without dislike | 9 → 1 | 94.7% | Both left dislike unknown |
| Correct name, retain two lodging conditions | 41 → 23 | 64.8% | Both used Robin, never Rowan; rebuild additionally placed Robin under aliases |

Both Person cards repeated information across preferences, context and
observations. The alias placement was weaker in the full rebuild; that is
not evidence that caching improves quality. A seventh case about two evolving
interests stopped on the sixth cold call: `cititations` instead of `citations`.
Validation rejected it before either update; its six calls ($0.058896) are
included in trial spend, not credited as savings. No retry or silent unknown.

| Six paired histories | Calls | Input tokens | Output tokens | Configured USD |
|---|---:|---:|---:|---:|
| Shared first dream | 93 | 77,633 | 1,820 | 0.693864 |
| Full update | 97 | 80,250 | 1,938 | 0.719520 |
| Incremental update | 39 | 16,059 | 804 | 0.160632 |

Update savings **77.68%**; including the same initial dream on both paths,
**39.54%** ($1.413384 → $0.854496). The 56 verified exact requests skipped
accounted for $0.551136, or **76.60%** of full update cost. The other two
calls were a draft and verdict difference, not cache hits. All 235 calls
including the incomplete cold case totaled $1.632912 by configured usage
estimates, not an invoice. These numbers cover reflection, not the development
conversation, local processing, or an entire installed system.

12 of the 56 matched batches produced different notes on fresh inference.
One reused note treated a long-stay preference as unspecified even though it
was present in another batch. The final answer reconciled it this time.
An unchanged prompt does not imply a correct or stable note. Future trials
should include several successive updates, dense conflicting histories, missed
exceptions and periodic fresh checks. Test retrieving original evidence as
an independent change, not as a hidden advantage for one arm.

## Deterministic full-card parity

From `apps/observatory` in the test environment:

```sh
PYTHONPATH=.:tests python -B -m unittest test_incremental_trial
PYTHONPATH=. python -B tests/incremental_trial.py
```

All 30 paired 15-field Soul payloads (including citations and input lists)
matched byte for byte with dense scripted responders: 32, 100, 500, 1,000
and 5,000 starting rows, each cold, unchanged, appended, late withdrawal,
early withdrawal and forced refresh. At 5,000 rows, 2,449 reflection calls
became 94 unchanged or 109 on append or late withdrawal. Removing the second
entry shifted every group and saved **nothing**. Neither did refresh or the
smallest history. These are mechanics, not a hosted 5,000-row quality test.

## Follow-up: five successive dreams with periodic rebuilds

The [opt-in implementation](../memory-first.md#incremental-dreaming) replaces
the trial subclass; the offline fixture now exercises the worker implementation.
[Decision 022](../decisions/README.md#022--reuse-exact-first-pass-requests-not-conclusions)
records why a restart is cold and why retries are not automatic after failure.

**Predeclared bar:** at least 40% lower pooled configured reflection cost
including startup and scheduled refresh, no new unsupported claim, loss of
target facts, faulty citation or missed correction. Three new synthetic
histories of 160 readings each, mostly unrelated, with small updates at the
end. One challenging field per history, not three complete live notebooks.
Astra via the same Gateway transport and low reasoning setting throughout.
Cycles 1 and 4 were actual full runs shared by both cost paths. Cycles 2, 3
and 5 had independent fresh and incremental generations with randomized arm
order. No transport replay, reroll or failed sequence. This exercised the
model's actual generation, cache and refresh path; database transactions,
preflight and worker scheduling were tested separately with offline fixtures.

All nine masked pairs agreed on supported facts and citations before unmasking.
The six shared full answers also passed. The map lessons acquired a globe
exception, then a corrected sketch, then no exception after withdrawal. An
initial all-day phone welcome became a morning restriction, then an explicit
afternoon welcome and finally weekend afternoons only. Bookbinding and ceramics
started separately, continued together, and survived a ceramics pause and
resumption before bookbinding ended. Neither arm resurrected withdrawn facts.

| Reflection path | Calls | Input | Output | Estimated USD |
|---|---:|---:|---:|---:|
| Always rebuild | 136 | 112,969 | 3,138 | 1.029272 |
| Full on 1 and 4, incremental otherwise | 91 | 61,008 | 2,117 | 0.572744 |
| Shared full cycles included in both | 53 | 44,305 | 1,165 | 0.401040 |

**44.35% lower estimated cost** including full cycles. Savings by history:
43.63%, 45.64%, 43.91% respectively. Update-only savings were 72.67%
($0.628232 → $0.171704). Through cycle four, immediately after refresh, savings
were only 36.98%. The 45 verified skipped requests accounted for $0.455560 of
the $0.456528 difference. The actual trial made 174 calls, estimated $1.200976
because the shared runs were performed only once. These are configured usage
estimates, not billing, end-to-end system costs or a forecast.

Twelve of the 45 matched reductions differed when freshly generated. The
observed agreement is not proof of long-term quality: only three histories,
one reviewer, sparse signal and short sequences. An early withdrawal can
still wipe out savings. Keep periodic fresh checks and the opt-in default.
All 206 Observatory tests and 30 scripted whole-card comparisons passed,
including a withdrawal during a cache hit, a forced transaction rollback,
owner recovery, a hard limit, and clean restarts. No live notebook was used.
