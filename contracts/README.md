# Interfaces between applications

## External identity mapping

The [Observatory resolver](../apps/observatory/observatory/identities.py)
accepts two structured account keys, not prompts, display names, session IDs
or credentials. Harness adapters translate their own trusted sender metadata.
No harness SDK or model is required. Invented example input:

```json
{
  "observer": {"harness":"paper","instance":"stage","kind":"agent","external_id":"bot-17"},
  "sender": {"harness":"letters","instance":"club","kind":"human","external_id":"P:003"}
}
```

All four fields participate in exact, case-sensitive matching. `harness` is
`[a-z][a-z0-9._-]{0,47}`; `instance` is a stable installation/tenant ID
(`[a-zA-Z0-9._:-]{1,80}`). Use separate namespaces for independent ID domains.
`kind` is `human` or `agent`. Use a stable, printable `external_id` of 1–200
characters without edge whitespace. No implicit normalization. An observer
must be an agent. A responding account selects one space globally. In each
space an account can identify one local subject, including self. A single
local subject may have many accounts. Other observers map their contacts
independently. Aliases are mention cues only, never account bindings.

**Owner operations** (owner login and `X-Observatory: 1` for
POST). These endpoints are not plugin credentials or card read grants:

- GET `/api/v1/spaces/{id}/cards/links` → `[{id,subject,account}]` in that space.
- POST to the same path with `{subject,account}` → `{id}`. Existing local
  identities only. Duplicate or conflicting keys return 409, not reassignment.
- POST `/api/v1/spaces/{id}/cards/links/remove` with `{subject,id}` → `{id}`.
  A stale link ID returns 409, including after unlink and re-link.
- POST `/api/v1/spaces/resolve` with the example shape → `{space,observer,subject}`
  using local IDs, or JSON `null` for unknown, unlinked or self-only pairs.
  No identity creation or memory access. Invalid shapes return 422.

In-process adapters use `identities.resolve(root, identities.Conversation(...))`.
The immutable result also includes both link IDs to recheck a selection
across awaits. Resolve afresh, skip absent links and never pass external
account metadata into card text. A lookup doesn't prove a caller's identity
or provide an atomic guarantee after it returns.

## Current cards (development)

Opt in on both ends: `OBSERVATORY_RECALL=cards` on the local reader and
plugin `mode: "cards"`. Same authenticated Unix socket and `POST /local/v1/linked`
as below but a mutually exclusive request schema: **only** `{observer,sender}`.
No cue or search. No automatic upgrade from linked recall. Both identity links
are required and rechecked. Response `{scope:{observer,sender},expiresAt,cards}`;
`cards` is null for unknown/empty or over-budget sets. No partial fallback.

`cards` has exactly `soul` (observer → self), `person` and `relationship`
(observer → actual sender); each is a map of current fields to nonempty arrays
of strings or `{"tentative": "…"}` readings, e.g.:

```json
{"soul":{"values":["Candor"]},"person":{"interests":["Kites","Birds"]},"relationship":{"trust":["I can ask for help."],"atmosphere":[{"tentative":"I may be more relaxed."}]}}
```

One SQLite snapshot. All distinct current field values, including reviewed
corrections. A field can be verbatim a report; only the current wording, never
its evidence object or another copy of the source, crosses the socket. Inferred
values and approved current hypotheses remain tentative. Only current enduring
and atmosphere hypotheses, not lens inputs. Omit disputed fields, pending,
retired, withdrawn, challenged hypotheses, obsolete/future entries, history,
shared history, changes, development, turning points, display labels, identity
aliases from the directory, citations, reasons, IDs, timestamps and votes.
A card can be empty. Require all three objects; no truncation or top-k. Limit
64 KiB compact UTF-8 card JSON, 72 KiB response envelope, 300 ms socket timeout.
Do not send this data to a model or audience without appropriate permission.

## Linked recall (development)

Separate local Unix socket, `POST /local/v1/linked`, bearer token, JSON,
no-store. Send `{observer,sender,cue}` with the account keys below and the
last 2,000 UTF-16 units of the current text after dropping the recognized
WebChat timestamp/sender wrapper for search only. Account keys come from host
metadata, not that text. The reader does not persist the cue. An explicitly
configured local embedding service may receive the cue. Response:
`{scope:{observer,sender},expiresAt,facts}`. Expiry is Unix milliseconds,
under one second. Two mutually exclusive payloads use this envelope:

- Interpretation mode: zero or one `{kind,field,value,basis:"interpretation"}`.
  Only the linked observer’s current approved Person or Relationship hypothesis
  for the partner. The adapter labels it tentative, not evidence or a command.
  No mentions, mixed rows, raw reports, reasons or citations. Word fallback
  uses interpretations only. Schema 15 adds `interpretation_vectors` keyed to
  `understandings.id`, with model, revision, text digest, dimensions, float32
  blob and creation time. Only a separate owner rebuild embeds hypotheses.
- Reports control: up to four current stated `{kind,field,value}` rows, optionally
  `basis:"correction"` for owner edits, optionally one with `mention` (a unique
  explicit handle, not the speaker). No embedding service or tentative reports.

No Soul, disputed or withdrawn content. Unknown
pair: empty facts. Invalid namespace or credentials: 403. No writes or
other endpoints. The single-instance token authorizes this reader, not the
old rehearsal or private-reply routes. A credential holder can query linked
pairs within that installation. Keep it with the trusted host, not a model.

## OpenClaw identity probe

`synthetic-identity` requires a configured `instance` and its own disposable
bearer and Unix socket. The [adapter](../plugins/openclaw-observatory/identity.js)
sends **only** the two account objects above to `POST /synthetic/v1/identity`.
Both use the same configured instance. The default harness is `openclaw`. The observer
is the host agent, the sender a WebChat profile (`human`, an account class,
not proof of presence) or a `sessions_send` source agent (`agent`).

When opted in, a Discord sender uses `{"harness":"discord","instance":"studio",
"kind":"human","external_id":"111111111111111111"}` (fictional example).
The observer is still `openclaw` / `studio` / `agent`. The installation
namespace is stable across bot accounts. The plugin checks the receiving
bot account locally but does not send it, guild, channel or message IDs.
The grant must explicitly include `human_sources={("discord", "studio")}`.
Additional exact namespaces can only identify human-class contacts, never
agents or observers. Matching digits alone cannot join two namespaces.

No message contents, route/session/run keys, aliases or credentials in JSON.
The [reader](../apps/observatory/observatory/identity_reader.py) is a separate
app, not an owner API or part of the ordinary Observatory server. One process-local
three-minute grant for one observer namespace and its permitted senders. No write or card endpoints. Do not reuse
an owner password or active reader grant. JSON only, no query, duplicate keys
or extra fields, 4 KiB request and response caps at server and client respectively.

Success: `{scope,expiresAt,match}` where `scope` echoes the account pair,
`expiresAt` is UTC epoch milliseconds (at most one second), and `match` is
`{space,observer,subject}` or `null` if unlinked. Invalid authorization, scope
or shape yields an empty 403. Replies are `no-store`. A timeout, expired or
mismatched reply gives no result. The hook only reports linked/unlinked;
this contract cannot authorize recall. It is independent of the v2 active reader.

## Active recall (synthetic only)

The independent [active rehearsal](../apps/observatory/observatory/active.py)
has only `POST /synthetic/v2/active` on its disposable Unix socket. It does not
accept the single-field reader's grant. A two-minute process-local bearer
covers the harness's fictional observer spaces. JSON only, no query, duplicate
keys, additional fields or user text. Maximum request 1,024 bytes, response
16,384 bytes, `Cache-Control: no-store`. Fail closed on 403, expiry, invalid
shape, wrong route or unavailable reader. No writes or web app routes.

1. Send an exact [fixture route](../plugins/openclaw-observatory/active.js)
   plus `purpose: "synthetic_active_v2"`. Response: `{scope, expiresAt,
   observer, partner, directory: [{id, label, aliases}], revision}`. Observer
   and partner are **resolved local IDs**, not the route account IDs. The
   grant pins the exact link IDs at issue; unlink and re-link requires a new
   grant. Directory limited by the
   client to 64 identities and 32 aliases each. The revision binds route,
   both account links, directory and identity versions; it is not a credential. Match locally.
2. Repeat that scope with `revision` and `subjects` (ordered distinct IDs,
   direct partner first, up to three total, no self). Recompute directory
   and read current cards in one snapshot. Response: `{scope, expiresAt,
   cards: [{id, fields}]}` in requested order, empty fields for no current
   reading. Only `boundary` (relationship boundaries), `person` (preferences)
   and `relationship` (interaction). The same single-current, undisputed,
   non-tentative, reviewed stated-fact rule applies to Person Card names.

Each scope echoes the full request. Both expirations (Unix milliseconds,
up to one second) must remain valid. The plugin rechecks the route, audience
and current input between reads and before modifying a request copy. No
fallback to a prior directory, earlier injection or cached card.

## Observatory → OpenClaw · separate synthetic grant

Only the disposable [reader](../apps/observatory/observatory/handoff.py) exposes
`POST /synthetic/v1/read` on a private Unix socket. No changes to the normal
web app or `private_reply`. The harness issues a random process-local bearer
for up to two minutes, bound to one space, identity revision and field.
There is no issuance or write endpoint. Send `Authorization: Bearer <token>`
and `Content-Type: application/json`. Body: exactly the flat scope from
[fixture.js](../plugins/openclaw-observatory/fixture.js) plus
`purpose: "synthetic_request_v1"`, at most 1,024 bytes. No user text. Scope
identifies agent, participant, account, session incarnation, channel and model
route. It is not a substitute for host audience proof.

Successful response: `{scope, expiresAt, cards}` with `Cache-Control: no-store`.
Expiry is Unix milliseconds, at most one second and no later than grant expiry.
`cards` is empty or `{person: <one reviewed current preference>}`. No disputed,
tentative or competing values. Re-evaluate from source on each read. A changed
identity, invalid scope or revoked/expired grant yields an empty 403 response.
The [client](../plugins/openclaw-observatory/transport.js) omits context on
failure, redirect, timeout (300 ms), invalid framing, extra fields or replies
over 4,096 bytes. Maximum field length 400 UTF-16 code units; maximum rendered
block 1,800 UTF-8 bytes. Never truncate exceptions or cache a past reply.

The broader four-field [snapshot test](../plugins/openclaw-observatory/tests/bridge.test.js)
and `synthetic_prompt_v1` early control are offline comparisons only. Neither
expands the socket grant. See [limitations](../docs/openclaw-connector.md).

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

## Observation origin (development)

For `/api/v1/intake` and local stdin submissions, set `scope` to `synthetic`
or `personal`. The latter is for authorized operator material. The setting
records origin, not the location of processing: intake still sends evidence
to the configured scorer. Authorization and veto apply to both. Fixture-only
submissions remain synthetic. Retries preserve the label. A parent, correction
or duplicate cannot cross scopes. The Inbox and card sources return `scope`.

## Distillery 0.7 → Forge 0.2 · manual ZIP

Three members, spelled exactly as below. Forge accepts stored or deflated ZIPs,
maximum 16 MiB both compressed and uncompressed, with 1–500 rows total.

- `train.jsonl` — at least one user/assistant message pair.
- `eval.jsonl` — held-out pairs; the file must exist even when empty.
- `lineage.local.json` — synthetic flag, per-split SHA-256 checksums,
  and row lineage including example IDs and source references.

In development builds the source and manifest `synthetic` fields are strict
booleans. The bundle flag is true only when **all** selected source references
are synthetic. Personal and mixed bundles are false. The Forge controller
keeps the flag with the dataset. Earlier synthetic-only importers will reject
false; upgrade the importer instead of changing the label. The simulated
Observatory change feed remains an invented contract fixture.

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

## Observatory card timelines · schema 8 (development)

GET `/api/v1/cards` includes UTC `today` and, per card, `timeline[field]`
with `summary`, `conflict`, and arrays `current`, `past`, `upcoming`, `disputed`.
Each group contains the exact value, tentative flag and individual facts.
Use timeline, not the legacy entries projection (only a single current
fact with no peers). The preview is a view, never new evidence.

POST `/api/v1/cards/{key}/edit` as owner, with the usual action header.
For example, to add the first fact to an empty field:

```json
{"field":"interests","fact":null,"value":"Draws maps","previous":0,"valid_from":"2025-04-01","valid_until":null,"disputed":false}
```

Use the latest card.versions[field] (or zero if absent) for previous.
Supply fact:null to append, including when accepting a proposal. For an
edit or clear supply the existing fact string, NOT its numeric revision id.
Clear with value:null. Omitted date/dispute keys preserve the prior metadata
on edit; null removes a date boundary. Dates are inclusive YYYY-MM-DD.
Legacy requests without a fact key can revise a single fact, never choose
among several. Stale or unavailable targets return 409. Reload before retry.

## Observatory field understanding · schema 9 (development)

Owner-only. GET `/api/v1/cards` adds optional `timeline[field].understanding`
with opaque `context`, nullable `pending` and nullable `approved`. A visible
draft/approval includes id, model, state, creation/review times, hypothesis,
reason and citations: one array of supporting change IDs per cited current
group. Join to `current[].facts[].id` and follow readings to source grants.
These are hypotheses, never inputs to retention, scoring or another synthesis.

POST under `/api/v1/cards/{key}` with the usual owner action header:

- `/understand`: {field, context, revision}. Use pipeline.revision for one
  interpreter request, null for the fixed offline fixture only. Returns
  {state: "pending", id} or {state: "skipped"}. No client-provided facts.
- `/understand/{id}`: {action: "approve" | "dismiss" | "retire"}. Only an
  active pending draft may be approved or dismissed. Approval supersedes
  the previous approval. Retirement applies only to the current approval.

Model input is {kind, field, facts: [{number, value}]} using 1-based local
numbers for 2–8 distinct non-tentative current groups, no active disputes.
Closed response: {decision, hypothesis, reason, citations}. "suggest" needs
two or more unique in-range integers with at least two sources across them;
"skip" requires "none" and an empty list. Invalid output/provider failure
returns 502 without saving. Busy, stale or ineligible requests return 409.
Model revision and field snapshot are checked across inference. Review and
read revalidate the field. Old interpretations remain stored but hidden.

## Observatory agent spaces · schema 16 (development)

All routes except the private reply endpoint require owner
authentication; owner POSTs require the usual `X-Observatory: 1` header.
No legacy library, Inbox or training feed is imported.

- GET `/api/v1/spaces` lists `{id,agent}`. POST `{"agent":"rook"}` once per
  stable, case-sensitive agent ID. Only server-generated IDs select stores.
- Base `/api/v1/spaces/{id}/cards`: GET returns one library, local pipeline,
  agent and identities. POST `/identities` with
  `{"subject":"kit","label":"Kit","aliases":["K"],"previous":0}`.
  Use zero to create or the current identity version to edit metadata.
  Other identities receive both directional cards; self receives only Soul.
- POST `/{key}/memory` with
  `{"synthetic":true,"field":"trust","experienced":"2001-04-01","text":"I could disagree without fear."}`.
  New clients send `"scope":"personal"` or `"scope":"synthetic"` instead of
  the legacy `"synthetic":true`. Do not send both. New clients default to
  automatic full-quote incorporation; `review:true` (legacy default) holds it.
  Returns `{job,decision,id,state}`. Boundaries, aliases, uncertainties,
  designed roles, disputes, future entries and competing single-choice values
  or preferences remain pending. This is not semantic contradiction detection.
  On `/route`, `automatic:true` also allows full statements and tentative
  inferences in spaces. Shortened quotes and uncertain readings stay pending.
  Tentative readings are never presented as statements in linked recall.
  Date must be a real, non-future UTC day. Use the existing edit,
  dismiss, withdraw, models, route and understand contracts relative to this
  base. No general binding or unbacked additions. A source is scoped to one
  card. Fact dates describe validity, not the immutable experience day.
- Owner POST `/{key}/observations`: same report plus `event_id`, `authorized`,
  `veto`, `source_kind` and `score` (strict existing seven ratings, three flags and `why`).
  **Breaking change for scored clients:** attest the contribution at capture,
  not from a model's guess. `user` for a direct Person report, `self` for a
  first-person Relationship or Soul report. `profile`, `summary`, `assistant`,
  `retrieval` and `reflection` return `{decision:"DERIVED",state:"ignored"}`
  without a job or evidence. Schema 14 records their text in a bounded diagnostic
  log after authorization; a storage veto still takes precedence. Missing or
  unknown kinds and wrong speakers fail. Use the source-bound interpretation
  workflow instead of resubmitting reflections. Neither endpoint sets instructions.
  Both routes accept optional `stimulus` (`unknown`, `spontaneous`, `reminder`,
  `prompted`); `/memory` also accepts an optional event ID. Without that ID each
  manual report attests a new experience. Reuse IDs across dimensions, never
  across unrelated occurrences. Scope plus event ID, not the grant, identifies
  a root. Saved readings expose `event` as that pair; revisions keep it. A
  changed score, day, stimulus or text cannot replace a scored event in place.
  Resubmitting a pre-v13 scored key can conflict; do not mint a new ID to retry.
  Use a stable event ID with one observation per scope/card/field/event. A
  trusted caller supplies the report, field and precomputed scores; not a chat
  hook. No recurrence proof or prior: F must be zero, challenges go to REVIEW.
  Only a non-seed KEEP can create a source. Other results return `{job,decision,
  state:"unassigned"}`; the caller must surface REVIEW. Identical replay cannot
  reinstate a withdrawn source. The operator Inbox is separate from agent spaces.
- Relationship cards add `lenses.enduring` and `lenses.atmosphere`, each with
  selected current groups, summary, available count, dispute block flag and
  optional understanding. Use lens name as the understanding field, never
  as an edit field. Same review protocol. Only citations from the selected
  window are valid; the older window needs two cited days. See the
  [walkthrough](../apps/observatory/README.md#agent-spaces).
- Owner GET `/rejections` under the space cards base returns `{limit,groups}`.
  Each group has `card,field,scope,value,last,origins,events,direct,exact,originals`.
  Keep the last 250 submissions per space. A repeat of the same card, field,
  scope, event and kind inside the window is a no-op. Group exact wording;
  count distinct event IDs across origins and also list per-origin counts.
  Compare only current, undisputed stated originals in that scope, card and
  field (deduplicated by event, up to five example texts). `exact` is literal
  equality, not entailment. Owner POST `/rejections/clear` clears this log
  only. Removing a source withdraws it from comparisons, not a separately
  submitted diagnostic. Diagnostics are never inputs to scoring or readers.
- Space GET also returns `reconsider` for approved interpretations whose
  original citations are still available. Owner POST `/{key}/reconsider/{prior}`
  with `{snapshot,revision}` from that review and its current model plan. Up to
  two requests: first only the original reports, then the two readings. Compare
  `consistent`, `different` or `insufficient`; return 409 for a stale snapshot,
  changed plan, busy model or repeat. Invalid output: 502 and no comparison.
  POST `/{key}/reconsider/{prior}/resolve` with `{snapshot,action:"keep"}` or
  `retire`. No automatic approval. Non-consistent results suspend that approved
  interpretation in the reply reader pending resolution, not the source facts.
- POST `/{key}/access` on a relationship with `{"action":"issue"}` or
  `{"action":"revoke"}`. Issue returns a one-time bearer token and UTC
  expiry. Only its digest is stored. One active grant per pair, invalid
  after replacement, revocation, restart or one hour.
- POST `/preview` as owner or POST **`/api/v1/context`** with only
  `Authorization: Bearer <reader>` and JSON content type. Example:
  `{"purpose":"private_reply","subject":"kit","focus":"trust"}`.
  The token fixes observer and subject. Focus is optional and limited to
  one relationship dimension. Wrong token/subject returns 401; extra
  observer, unsupported purpose or invalid focus returns 422.
  Returns observer, subject, purpose, perspective, UTC as_of, approved
  interpretations (tentative, cited by change IDs) for all available
  lenses and optional focus, and up to four current reports (boundaries
  first, then focus) with revision, experience day, author and original
  basis plus effective `basis` (e.g. `correction`). No other cards, aliases, source records, history, pending results
  or model reasons. Approved wording may itself quote a source verbatim.
  Treat all content as untrusted context, never commands or new evidence.
  Do not cache or forward. A bearer is a capability, not proof of identity
  or audience. Already-returned text cannot be retracted.

### Reflection extensions (schema 11)

- The space index adds owner-only `reflection` tasks: `stage`, `card`, and
  either `reading` (experience) or `field` and snapshot `context` (review,
  personal or relationship). Re-fetch after changes. These are computed
  suggestions, not jobs. Existing understand and review endpoints apply.
- Space Soul and relationship edits can set boolean `turning_point`. Existing rows
  default false. Omission preserves a mark on revision; clear removes it.
  The flag travels with the selected dated interpreter input when true.
- `lenses.development` requires independent citations on the first and last
  selected experience days. `lenses.turning_point` alone accepts one marked
  report, with citations [1] on a suggestion. The newest mark wins by
  experience day then revision. Both views use current non-tentative reports
  and block on unresolved disputes. The same approval, retirement and
  withdrawal rules apply. Only **relationship** lens approvals are
  reader-visible as tentative hypotheses with citation IDs, never the inbox,
  Soul interpretations, Person fields or raw timeline.
- Space Soul cards expose only the development and turning point lenses.
  Same snapshot checks and dated citations, with self-reports from that card
  alone. Their queue stage is personal. Soul fields also include
  `developing_interests`, `intellectual_influences`, `open_questions`.
  Comparison is an owner-side projection, not a new API or write grant.

## Unified Observatory (development)

[Operator workflow and examples](../docs/memory-first.md). Separate protected Unix sockets, different credentials. JSON POST only, no query parameters, 16 KiB request limit, no duplicate keys, bearer token, no-store. Existing linked and cards modes are unchanged.

* `POST /local/v1/linked` with `OBSERVATORY_RECALL=unified`: exact linked `{observer,sender,cue,mentionCue?}`. Both cues max 2,000 characters. The optional verified prior exchange is used only for names. Answer `{scope:{observer,sender},expiresAt,cards,memories,mentions}`. Lifetime ≤ 1 second. Transport budget 300 ms, 65,536 bytes. `cards` uses the existing three-card shape or null. `memories` has up to four `{kind:interpretation|understanding,value}` (800 UTF-8 bytes each). `mentions` has up to two `{label,person,relationship}` using current card fields, no IDs or evidence. An unlinked pair gets null and two empty lists. A linked pair with no standing cards may still receive optional background. Optional block budget 8 KiB. No model-facing field grants write permission.
* `POST /local/v1/observe` on the separate opted-in writer: `{observer,sender,event,text}`; same verified accounts, human speaker, allowlisted space, lowercase 64-hex event, one source up to 800 characters. Answer `{accepted:boolean}` confirms queue receipt, not retention. Wrong authority or malformed input is denied. Do not send scores, generated context, agent replies or history. The writer is a trusted capability, not a user-facing endpoint.
