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

**Observatory 0.5.1**, formerly Asterkeep, stores local settings and a SQLite
queue. Preset examples use fixed scores. A model-scored trial instead needs an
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

The development [OpenClaw connector](openclaw-connector.md) can provide the
three current cards for a linked pair or perform a separate topical lookup. It never captures conversations into Observatory.
The owner can submit direct reports or pre-scored observations separately.

## Single-user target

[Decision 007](decisions/README.md#007--carry-context-across-channels) separates
continuity from delivery. The account pair selects the current perspective;
the room does not create a new relationship. The opt-in `linked` mode uses
one socket request. The earlier identity-only and two-request modes remain
as experimental controls. SDK tests use disposable hosts, not a deployment.

## Original experiences versus feedback

[Decision 008](decisions/README.md#008--memory-must-not-corroborate-itself)
uses the existing scoped event key to count support. An interpretation is a
review artifact, never a new event or standing instruction. Automation must
label generated context before intake. A read does not touch a score, timestamp
or revision. The owner can request a blind comparison on original reports
without using the previous belief to select matching text. This does not
control external profile files, other memory plugins, or the model's own habits.

## Where the boundaries are

A correction in one application doesn't erase a previously exported file.
Withdraw the matching bundle in Forge too, and account for any adapter copies.
A new model is never promoted into a running assistant by this pipeline.
See [contracts](../contracts/README.md) for the precise handoffs and
[deployment](../deploy/README.md) for the separate data paths.

## Experimental memory-first path

[Schema 16 and unified recall](memory-first.md) add a separate opt-in worker, capture grant, independent interpretations and understandings, and scheduled card consolidation. Older card-first paths and their safety boundaries remain separate.
