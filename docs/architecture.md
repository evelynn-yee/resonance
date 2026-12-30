# How the parts fit

```text
Preset events or authorized personal observations
  │
  ▼
Observatory :8765 ── local records, decisions and review queue
  ┊
  ┊ proposed permissioned change feed — no live connector
  ┊
Distillery :8766 ◀── local sources or simulated change pages
  │
  │ human review → manual export → labelled ZIP → manual import
  ▼
Forge controller :8767 ◀── paired worker polls for jobs
  │                        └─ CPU rehearsal or optional training runtime
  └─ operator reviews outputs and adapter artifacts
```

**Observatory**, formerly Asterkeep, has an independent scoring sandbox
with local settings and a SQLite queue. Published 0.5.1 is the synthetic
pilot; the schema 18 notebook below is unreleased. Preset examples use fixed
scores. A model-scored trial instead needs an
explicit scoring profile and a suitable endpoint. A retained observation has
no automatic right to become training material.

**Distillery 0.7.1** keeps a separate SQLite library. It records which source
and curator revision produced a reading, and which approved examples came from
that reading. The simulated upstream feed is local only; use the built-in story
for the export exercise. There is no cross-service database access.

**Forge 0.2.1** separates the always-on controller from the compute machine.
The desktop agent is a native process. The controller and the optional ROCm
training environment are different container images. The worker receives
examples and settings, not the Distillery owner password or the source lineage.
Forge also has an independent CPU experiment for recovering weight differences
after GGUF quantization. Lower weight error is not evidence of better behaviour.

## Notebook and connector · unreleased

`/notebook` is the owner directory and review screen. The owner service manages
one registry and separate SQLite stores per observer. It can queue an original
report, not generate a reading inside the request. A separate worker interprets
and screens the source, builds tentative patterns across current readings and
consolidates them into cited card revisions. Cards are projections, not new
evidence. Correcting or withdrawing a source retires affected descendants.
The notebook is not a training dataset.

[Decision 007](decisions/README.md#007--carry-context-across-channels) separates
continuity from delivery. Exact linked accounts select the observer and partner,
not a room or display name. The [OpenClaw connector](openclaw-connector.md)
uses `unified` only; the reader requires `OBSERVATORY_RECALL=unified`.
One private lookup can supply current cards and optional contextual memories.
The separate writer can queue only an eligible, bound human report after a
validated turn. Reading does not grant write access. Neither socket nor the
worker starts with Compose. Synthetic modes are offline test controls only.

[Schema 18](memory-first.md#cutover-and-rollback) retires the manual library.
New stores omit it. Upgrades freeze historical records in `archive_*`, clear
old reader grants and retain notebook records, identities and links. There is
no import into live memory. Stop all readers and writers and verify a cold
backup of both mounts before upgrading. Roll back only by restoring that pair
with its matching old build. See the [owner contract](../contracts/README.md#owner-notebook-schema-18)
and [decisions 010–014](decisions/README.md#010--one-authority-for-unified-recall).

## Original experiences versus feedback

[Decision 008](decisions/README.md#008--memory-must-not-corroborate-itself)
separates original reports from retrieved or generated text. The worker
interprets an experience without using old cards or understandings as evidence.
An interpretation is not an event or standing instruction. A read changes
no score, timestamp or revision. These boundaries cannot prevent a person
from pasting an echo or control other plugins, profiles or model behavior.

## Where the boundaries are

A correction in one application doesn't erase a previously exported file.
Withdraw the matching bundle in Forge too, and account for any adapter copies.
A new model is never promoted into a running assistant by this pipeline.
See [contracts](../contracts/README.md) for the precise handoffs and
[deployment](../deploy/README.md) for the separate data paths.
