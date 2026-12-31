# Hybrid worker: charge, invalidate, reconsider

Offline only. Run from `apps/observatory` in the project Python environment:

```sh
PYTHONPATH=.:tests python -B tests/dream_scale.py --hybrid --incremental
PYTHONPATH=.:tests python -B -m unittest test_hybrid_budget test_hybrid_continuity
```

The scale fixture seeds synthetic accepted interpretations, not episodes.
Each size uses one space with a scripted one-passage journal and deterministic
vectors. Every leaf returns a non-null reduction. Run three commits on the
same unchanged evidence with refresh interval two. Verify counts against
transport calls, unchanged serialized cards on passes two and three, reopen,
check cited IDs and withdraw an uncited dependency. The explicit offline
ceiling is 10,000; the operator default of 512 intentionally stops a first
5,000-row example of this shape rather than authorizing it silently.

| Readings | Initial | Warm | Forced full | Reused warm batches |
|---:|---:|---:|---:|---:|
| 32 | 8 | 6 | 6 | 0 |
| 33 | 12 | 6 | 10 | 4 |
| 100 | 22 | 9 | 17 | 8 |
| 500 | 70 | 21 | 53 | 32 |
| 1000 | 134 | 37 | 101 | 64 |
| 5000 | 644 | 172 | 486 | 314 |

Counts are reflection generations, excluding local scores. The initial run
reviews a new draft; the identical passage already exists on both subsequent
runs. Compare warm with forced full, **not** initial. At 5,000, 314 fewer
calls are accounted for by 314 hits. At 32, there is no reuse benefit.
Additional journal entries can dominate review cost. Real model answers,
latency, recall quality and billing have not been measured by this check.

Worker tests also change and remove receipts, interleave writes from a second
SQLite connection, cancel an owner request, exceed a cap before scoring or
partway through a cycle, and check that retries share the ceiling. Recovery
tests cover an unrelated surviving entry, an omitted contradiction veto and
non-contiguous journal numbers after equivalence filtering. No model service,
operator data or installed memory provider is used.
