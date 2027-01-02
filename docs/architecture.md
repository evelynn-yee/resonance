# How the parts fit

## Scoring and training applications

```text
Preset events or authorized personal observations
  │
  ▼
Observatory :8765 ── local records, decisions and review queue
  ┊
  ┊ proposed change feed (simulated, no live handoff)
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
pilot; the schema 22 notebook below is unreleased. Preset examples use fixed
scores. A model-scored trial instead needs an
explicit scoring profile and a suitable endpoint. A retained observation has
no automatic right to become training material.

**Distillery** keeps a separate SQLite library. It records which source
and curator revision produced a reading, and which approved examples came from
that reading. The simulated upstream feed is local only; use the built-in story
for the export exercise. There is no cross-service database access.

**Forge** separates the always-on controller from the compute machine.
The desktop agent is a native process. The controller and the optional ROCm
training environment are different container images. The worker receives
examples and settings, not the Distillery owner password or the source lineage.
Forge also has an independent CPU experiment for recovering weight differences
after GGUF quantization. Lower weight error is not evidence of better behaviour.

## Notebook and connector · unreleased

The [published scoring app](../README.md#choose-a-build) and the development
notebook are different builds. The scoring queue does not feed the notebook.
Each observer has a separate store. The reader and writer resolve the same
linked identities but have different permissions.

```text
OpenClaw host                         Observatory
Plugin ── verified pair + cue ──────► reader ──► current projections
       ◄── cards, optional context ──┘
       └── eligible completed turn ─► writer ──► experience queue
                                                       │
Owner web UI ── authorized reports ────────────────────┤
                                                       ▼
                                              notebook worker
                                    interpretation → dream → compaction
```

The diagram shows data flow, not one process per container. The standard
`compose.yaml` starts the web app only. The [private pilot](pilot-deployment.md)
uses one supervisor with the web process enabled by default. The reader,
writer and worker are separate child processes when enabled. The plugin
runs in OpenClaw and communicates over private Unix sockets. Granting the
worker a remote model route does not authorize sending live recall cues.

`/notebook` is the owner directory and review screen. The owner service manages
one registry and separate SQLite stores per observer. It can queue an original
report, not generate a reading inside the request. A separate worker interprets
and screens the source, builds tentative patterns across current readings and
consolidates them into cited card revisions. Cards are projections, not new
evidence. Correcting or withdrawing a source retires affected descendants.
The notebook is not a training dataset.

[Decision 007](decisions/README.md#007--carry-context-across-channels) separates
continuity from delivery. Exact linked accounts select the observer and partner,
not a room or display name. The [OpenClaw connector](../plugins/openclaw-observatory/README.md)
uses `unified` for real notebooks; the reader requires `OBSERVATORY_RECALL=unified`.
One private lookup can supply current cards and optional contextual memories.
The separate writer can queue an eligible bound human report, or an explicitly
authorized [exchange](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#conversation-episodes) including the final
plain assistant reply, only after a validated turn. Reading does not grant
write access. Synthetic modes are offline test controls only.

[Schema 22](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#cutover-and-rollback) starts with fresh mounts or an [offline copy of schema 20 or 21](notebook-maintenance.md).
A worker screens original reports and retains accepted interpretations.
Dreaming revisits salience and publishes new card revisions; optional compaction
runs last. A correction replaces a source rather than rewriting it in place.
Withdrawal clears the source wording and retires dependent records. Archive
links target real interpretations, not generated summaries.
See the [owner contract](../contracts/README.md#owner-notebook-schema-22)
and [design decisions](decisions/README.md).

### Learned cards and owner edits

The default full [hybrid dream](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#hybrid-dreaming) adds an
owner-only journal to a card revision, not another evidence store. Discovery
and the foundation questions read current interpretations only. Organization
and ranking reconsider journal candidates, then separately verify each chosen
title and original passage against the interpretations. The journal is not
separately embedded or served to the connector. It shares atomic publication
and withdrawal with its card. Entries with surviving sources can be reviewed
again, never restored as evidence. See [decisions 027–030](decisions/README.md).

A starting card (Dream #0) and later owner adjustments affect the direct
card shown for a linked pair. They do not create evidence or change citations.
Clearing a displayed value is not withdrawal: the original may still be found
through other recall paths. See the [owner API](../contracts/README.md#owner-ui-and-api--creating-and-editing-cards).

## Original experiences versus feedback

[Decision 008](decisions/README.md#008--memory-must-not-corroborate-itself)
separates original reports from retrieved or generated text. The worker
does not consume old cards as fresh observations. In episode mode only, the
visible response is evidence of a conversational act, not proof of the facts it
asserts, private feelings or an executed external action.
An interpretation is not an event or standing instruction. A read changes
no score, timestamp or revision.

The conflict filter for contextual snippets examines only the latest 128
current interpretations per perspective. Older records can still match a
search. Do not rely on a later contrary statement to withdraw an earlier
record; use the explicit correction or withdrawal controls.

These checks cannot prevent a person from pasting generated text back into a
conversation. They do not control other plugins, profiles or model behavior.

## Where the boundaries are

A correction in one application doesn't erase a previously exported file.
Withdraw the matching bundle in Forge too, and account for any adapter copies.
A new model is never promoted into a running assistant by this pipeline.
See [contracts](../contracts/README.md) for the precise handoffs and
[deployment](../deploy/README.md) for the separate data paths.
