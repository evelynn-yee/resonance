# Interfaces between applications

## Observatory → Distillery · fixture only

Paste this invented page into Distillery's **Sources** contract test in a fresh library:

```json
{"synthetic":true,"instance":"lab","cursor":0,"changes":[{"op":"upsert","id":"n1","authorized":true,"text":"Mira: Would you like some company?"}]}
```

The cursor advances by the number of changes. Replaying the last page is
idempotent. A different instance or unexpected cursor stops processing.
Try a withdrawal with cursor 1 and `{"op":"withdraw","id":"n1"}` as the only
change. This is a simulation, **not** a request to a live Observatory endpoint.
The fixture is not exportable. See [Feed and sync](../apps/distillery/distillery/workshop.py).

## Distillery 0.7 → Forge 0.2 · manual ZIP

Three members, spelled exactly as below. Forge accepts stored or deflated ZIPs,
maximum 16 MiB both compressed and uncompressed, with 1–500 rows total.

- `train.jsonl` — at least one user/assistant message pair.
- `eval.jsonl` — held-out pairs; the file must exist even when empty.
- `lineage.local.json` — synthetic flag, per-split SHA-256 checksums,
  and row lineage including example IDs and source references.

The importer checks message shape, duplicate prompts, source leakage across
splits and consistency with lineage. Checksums detect mismatches; they don't
prove permission. Keep the same bundle ID for manual withdrawal. Do not send
the lineage file to workers or post it publicly.

[Exporter](../apps/distillery/distillery/workshop.py) ·
[Importer](../apps/forge/forge/protocol.py) ·
[Executable round trip](../apps/forge/tests/test_distillery.py)

## Forge controller ↔ worker

The versioned [protocol](../apps/forge/forge/protocol.py) defines jobs, leases,
progress, uploads and review. Upgrade both ends together. Results are local to
Forge; no public evaluation-result feed or automatic deployment exists.

## Observatory owner API · development card routing

No cross-app feed. With owner credentials, GET `/api/v1/cards` returns
`pipeline` (roles, available origins, blocked reason and revision). POST
`/api/v1/cards/models` with `X-Observatory: 1` and this JSON shape:

```json
{"revision":"replace-with-current-revision","roles":{"router":{"provider":"llama","model":"example-a"},"interpreter":{"provider":"openai","model":"example-b"}}}
```

Both roles accept either provider. Null roles clear the pair. Refetch before
POST `/api/v1/cards/{key}/route` with the same header, grant and current
pipeline revision. A null revision runs the offline fixtures only. No caller
URLs or keys. Each run returns id and state. Live calls require both destinations
and an unpaused runtime. Stale settings or grants are rejected, including a
recheck before escalation and publication. The original /interpret route
still uses the active scoring profile revision or null for offline.

Router output: route (propose/skip/escalate/human), field and value. Both
strings must be "none" except on propose, which requires a Person field
(preferred_name/preferences/interests) and verbatim evidence span. Escalation
uses the one-field interpreter (field/value/basis/reason). Only pending results
can be approved via edit. Human flags have no field and can only be dismissed
or hidden through source withdrawal. Skipped and failed runs cannot be applied.
