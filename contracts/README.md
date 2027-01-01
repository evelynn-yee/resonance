# Interfaces between applications

## Observatory notebook worker bindings

[Decision 039](../docs/decisions/README.md#039--one-providermodel-syntax-one-credential-binding-per-notebook-role)
uses `provider/model` in every area, independent of provider credentials.
The host's `set-model.sh` writes one private, atomic `model-AREA` binding;
`model_routes.Routes` validates the complete set for the worker. See the
[operator contract](../docs/pilot-deployment.md#per-role-models) for the ten
area names, file format, authorization and rotation. No change to connector
payloads, notebook storage or public HTTP routes.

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

### Owner directory (schema 22, unreleased)

Use **Contacts & linked accounts** on `/notebook`. Every directory and
notebook API request requires HTTP Basic owner authentication **and**
`X-Observatory: 1`, including every GET. The header prevents cross-site form
submissions; it is not authentication. Neither the sandbox intake token nor a
socket credential grants access. Responses are `no-store`.

- GET `/api/v1/spaces` → `[{id,agent}]`, sorted by agent. `id` is the
  server-generated 32-lowercase-hex space ID (`sid`), not a path or secret.
- POST `/api/v1/spaces` with `{agent}` → `{id,agent}`. Creates a separate
  store and the observer's local identity. A duplicate agent returns 409.
- POST `/api/v1/spaces/{sid}/identities` with `{subject,label,aliases?,previous}`
  → `{"people":[...]}` for the space, sorted by subject. Use `previous:0` to
  create or the current `version` to replace a label and aliases; a conflict
  returns 409. Omitted aliases mean `[]`. Agent and subject IDs are stable,
  case-sensitive `[a-zA-Z0-9._:-]{1,80}`. Labels and aliases are 1–64 characters;
  at most 12 aliases, distinct ignoring case. Each row contains **only**
  `{subject,label,aliases,version}`. No `reader` or `expires`. GET the
  [notebook summary](#owner-notebook-schema-22) to refresh `people`.
- GET `/api/v1/spaces/{sid}/links` → `[{id,subject,account}]` in that space.
- POST `/api/v1/spaces/{sid}/links` with `{subject,account}` → `{id}`. Existing local
  identities only. Self requires an agent account. Duplicate or conflicting keys
  return 409, not reassignment.
- POST `/api/v1/spaces/{sid}/links/remove` with `{subject,id}` → `{id}`.
  A stale link ID returns 409, including after unlink and re-link.
- POST `/api/v1/spaces/resolve` with the example shape → `{space,observer,subject}`
  using local IDs, or JSON `null` for unknown, unlinked or self-only pairs.
  No identity creation or memory access. Invalid shapes return 422.

In-process adapters use `identities.resolve(root, identities.Conversation(...))`.
The immutable result also includes both link IDs to recheck a selection
across awaits. Resolve afresh, skip absent links and never pass external
account metadata into card text. A lookup doesn't prove a caller's identity
or provide an atomic guarantee after it returns.

## Unified Observatory (development)

[Operator workflow and examples](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first). This is the only
operational connector contract in the unreleased schema 22 build. The plugin
must select `unified` and the reader requires `OBSERVATORY_RECALL=unified`.
Missing or obsolete modes fail closed. The route name `linked` refers to
account resolution, not a fallback mode. Use separate private Unix sockets
and distinct bearer credentials. POST with `Content-Type: application/json` only, no query parameters, 16 KiB
request limit, no duplicate keys or extra fields, `no-store`. Invalid credentials
or malformed bodies yield an empty 403. Never give a
model these credentials: a reader token can query linked pairs in the instance.

### Read

`POST /local/v1/linked` takes `{observer,sender,cue,mentionCue?}`. The two
[account keys](#external-identity-mapping) use the configured instance. The
observer is an OpenClaw agent; senders are OpenClaw accounts or human-class
Discord accounts. The adapter sends up to 2,000 UTF-16 units of current text
and optionally one verified previous exchange of up to 2,000 units for names
only. Only the current cue can go to the configured embedder.

Response: `{scope:{observer,sender},expiresAt,cards,memories,mentions,binding?}`.
`expiresAt` is Unix milliseconds, lifetime at most one second. The adapter
rejects stale or mismatched responses. Unified read timeout: `readTimeoutMs` (1–2,000 ms, default 1,500). Capture remains 300 ms. Response limit: 65,536
UTF-8 bytes. An unlinked pair or hidden recall gets `cards:null`, empty lists
and no binding. A linked pair may have optional context before any card exists.

- `cards` is null or `{soul,person,relationship}`: the observer's self-view,
  their view of the sender and their side of that relationship. Each map can
  be empty. Learned fields use one tentative value, e.g.
  `{"preferences":[{"tentative":"May prefer paper models."}]}`. Direct cards can
  also carry `{"foundation":"..."}` for a starting description or an owner edit of an allowed direct field
  (see [hybrid extension](#hybrid-notebook-extension-unreleased)). Use only
  [projected fields](../apps/observatory/observatory/fields.py) of current
  notebook cards, never the archive, unknowns, history, changes or citations.
- `memories`: up to four `{kind,value}` entries, `interpretation` only, 900 UTF-8 bytes each including the perspective prefix.
- `mentions`: up to two `{label,person,relationship}` entries from other
  current cards, no IDs or evidence. An ambiguous name blocks semantic guessing.
  The adapter budgets 8 KiB for optional background and never clips standing cards.

### Capture

`POST /local/v1/observe` takes `{observer,sender,event,text,binding}` on the
separate opted-in writer. Require the same verified accounts, a human speaker,
an allowlisted space, a lowercase 64-hex event and one original source of 1–800
characters. In default human mode, no agent replies. Neither mode sends scores, projected context, tools or previous exchanges. The reply
`{accepted:boolean}` reports queue receipt, not retention or delivery.

Only an opted-in human read on an unpaused notebook can return `binding`, an
opaque 64-lowercase-hex correlation value covering observer, subject, space,
both link incarnations and notebook generation. It is not a credential or model
input. A valid empty read with a binding can authorize capture. Missing or
failed initial lookup or a binding change disqualifies the turn. The writer
checks the links under the registry lock and rechecks permission at enqueue.
Update both ends together. There is no durable client delivery guarantee.

**Episode variant.** With `episodes:true` on the capturing unified plugin,
`OBSERVATORY_CAPTURE_MODE=episodes` on the writer and `allow_episodes` on the
notebook, require exactly two more fields: `thread` (64 lowercase hex digest
of the observer/partner route and session) and `reply` (1–2,000 printable
Unicode characters, with tabs/newlines allowed). Whole POST ≤16,384 bytes.
The digest is linkable, not anonymous. No clipping or fallback to human-only.
A different mode, changed original, cleared receipt or stale binding cannot
create a new reading. The writer scopes the digest to the link incarnations
and control generation. See [episode handling](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#conversation-episodes).

### Owner notebook (schema 22)

The owner page is `/notebook`. Base `/api/v1/spaces/{sid}/notebook` requires
owner authentication plus `X-Observatory: 1` on **all** notebook API calls;
`no-store`. No vector contents, raw provider responses, prompts or credentials
in responses. Text, IDs and derived history are still sensitive.

- GET base: observer, `people` (same format as the [directory](#owner-directory-schema-22-unreleased)), scope, receipt/current memory counts, vector count, controls (generation, recall, capture, episodes, paused, requested, last_success).
- GET `/foundations?subject=...&kind=soul|person|relationship` returns `version` (0 when absent), `subject`, `kind`, `slots`, `fields`, `themes`, `retired`, `theme_status`, `created`, `dream`, `older` and `current` (today's direct card projection, not an authorization). Pass `before=<version>` for the preceding revision. Soul requires the observer, the others an existing contact.
- POST `/foundations` with `{subject,kind,previous,fields,themes}` replaces the authored snapshot, not learned content. `previous` must equal the latest version (409 on mismatch). `fields` is a sparse map of basic keys; `themes` is an ordered list of up to 15 `{label,value}` pairs. Unique custom labels (≤64 characters, no colon); each rendered description including any `label: ` prefix must be printable, ≤800 UTF-8 bytes. Basic fields and individual theme values are limited to 600 characters. Omit withdrawn entries. Private history and displacements persist. No account linking, generation change, or capture grant.
- GET `/records?view=events|queue|interpretations|cards|dreams` returns `{items,before}` (20 most recent first, pass returned `before` for older records). Optional `subject`, `perspective=self|person|relationship`, `current=true` for derived rows. Dreams are space-wide. GET `/event/{number}` or `/memory/{number}` for local provenance. A grouped source has state `grouped`; each perspective has its own receipt, possibly `abstained` without a reading. The event detail alone may contain `exchanges:[{id,human,assistant}]` with null wording after withdrawal. Replacing or withdrawing any member or view withdraws the whole episode. Receipt numbers are for navigation only; mutations use stable event keys.
- POST `/controls` with `{generation,action}` for `allow` human only, `allow_episodes` including replies, `stop` either mode, `show|hide` unified recall, `pause|resume` processing, `dream|cancel` one requested run. Stale generation or invalid transition returns 409. No worker launch or provider settings here.
- POST `/report`: `{event,subject,perspective,scope,text,authorized,replaces?}`. Fresh 32-lowercase-hex receipt, existing local subject, explicit speaker perspective, synthetic or personal, 1–800 characters, authorization true. Person means the subject spoke; Soul and Relationship require the observer's own report. Identical accepted submissions are idempotent; wrong speaker, scope, capacity, pause, withdrawal or mismatched correction returns 409. No implicit overwrite.
- POST `/resolve` with `{event,action}`: `withdraw` invalidates evidence and descendants, `retry` requeues an exhausted operational error. No general accept endpoint. Malformed requests return 422.

## Owner UI and API · creating and editing cards

No schema or authorization changes. All endpoints below require the existing owner login and X-Observatory: 1, not connector credentials. No inference, linking, recall/capture toggles, evidence, journal, vectors or citations are produced by setup or owner adjustments.

### Create

Memory notebook → + New space → Stable agent ID, optionally expand Soul · starting card. Check Add a first contact to enter a distinct stable contact ID and display name; expand Person and/or Relationship · starting card. All three accept optional fixed fields and + Add theme. Create space selects it and opens the directory. No contact or descriptions are required. Aliases are optional in the API or editable afterward in the directory.

GET /api/v1/spaces/starting returns {slots:{soul:[...],person:[...],relationship:[...]},themes:15}. POST /api/v1/spaces still accepts {"agent":"wren"} and returns {"id":"…","agent":"wren"}. Optional full example:

```json
{"agent":"wren","soul":{"fields":{"values":"Careful phrasing"}},"contact":{"subject":"kit","label":"Kit","aliases":["K"],"person":{"fields":{"context":"Collects maps"}},"relationship":{"themes":[{"label":"Shared reading","value":"Early atlases"}]}}}
```

All three cards pass existing Edit validation before allocating a directory. Contact and any non-empty cards are written in the same child transaction as steward and observer identity before registration. The old agent-only payload remains valid. Invalid creation 422, duplicate agent 409.

### View and adjust

Memory notebook → Current card selector above the directory → View & edit card. Soul, Person, Relationship are selectable without any learned record. Tweak → Save tweak, Clear (hide), Reset (remove override). Each action confirms. An override displays its original and provenance. Learned record #… opens the unchanged cited record; Foundation & history opens the original Dream #0 editor and read-only Older revision navigation, including saved overrides and clear markers. Contacts, foundations & linked accounts still has the per-contact foundation actions. Removing a starting field/label from its foundation is a withdrawal, different from hiding a value by Clear. Cards records and the Learned cards count refer to evidence-derived revisions, not this direct projection. Delivery still requires eligible links and recall; owner edits do not erase or mask original evidence in other surfaces.

Owner base /api/v1/spaces/{sid}/notebook. GET /foundations?kind=person&subject=kit returns version (foundation snapshot ID, 0 if none), card (learned card memory ID or 0), blocked, current, entries [{source:'authored'|'learned',field,slot,original,value,adjusted,editable}], plus existing fields/themes/history. Use the field key exactly as returned; an authored theme uses e.g. theme:shared reading, not its temporary slot. Edit the entire displayed string for themes. value:null means hidden. Optional ?before=VERSION pages the immutable history backwards; current and entries are always today’s projection. POST /foundations still replaces the full starting card {subject,kind,previous,fields,themes}; UI also includes card for stale checks. Replacing/removing a starting value cancels its own override only.

POST /foundations/override with {"subject":"kit","kind":"person","card":0,"previous":2,"field":"context","source":"authored","action":"tweak","value":"Collects paper maps"}. Supply card and previous from the latest GET's card and version; each accepted change returns a fresh snapshot. For clear or reset omit value. Tweak text must be printable, nonblank, <=600 characters / 800 UTF-8 bytes, no authorization, withdrawal or injected context. The 20,000-byte envelope reserves the longer version to permit Reset. Wrong revision, missing/held value, protected original or reset without an override: 409. Invalid payload/wording: 422. Errors include no wording. Clearing hides only this direct card value, not the source, mentions or retrieval. New learned revision ends its learned overrides; evidence withdrawal disables them even before any next dream. Pending/stale gates precede edits. Owner overrides are {foundation:...} only on direct-pair projections, never learned facts; unchanged learned values remain {tentative:...}. The matching plugin accepts direct edits on allowlisted classic fields too, never in mentions.

Immutable foundation_versions snapshots optionally hold overrides:{card,authored:{field:text|null},learned:{field:text|null}}; card is 0 when no learned adjustments. Authored overrides stay tied to the exact base seed (custom theme by normalized label, independent of moving ranks), learned values to one memory ID. Verification checks scope, slot, source and wording against current or retired original cards. Historical matching-title collisions use corrections.historical; a historical learned statement competing with an active same-title seed is withheld with the seed instead of asserting either as current. Exact title alone and 15-slot pressure temporarily shadow seeds, not permanent retirement. Named stable fields and separately verified semantic decisions keep their own retirement rules. No old tombstones rewritten.

### Processing and current cards

Notebook worker routing is operator-only, not part of the HTTP or connector
payload. In role mode, use `--model-keys` and the independent bindings documented in the [operator guide](../docs/pilot-deployment.md#per-role-models). The following local-scoring description applies to **legacy CLI mode only**. `--interpreter` reads original reports. `--fit-with-interpreter` opts
into a separate source/reading check by that model instead of the local
profile. Explicit `--reflector` covers dream writing, selection and evidence
review on interpretations, never intake; hybrid grouping uses the interpreter.
Without `--reflector` the interpreter still writes dream notes and the local model checks them. Salience and redundancy
stay local. No automatic transport fallback. See [role configuration](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#choosing-model-roles).

CLI `dream` and `run` default to at most 512 new reflection generations per
dream. The optional `--reflection-limit` (1–100000) overrides this. Only a
`SourceRace` permits bounded automatic retry in `run` with remaining calls.
Optional `run --incremental` is process-local. It requires a schedule,
`--dream-revision`, `--full-every` and `--reflection-limit`. The existing
owner dream request forces fresh reflection, including after an incremental
failure blocks automatic runs. `DreamBudgetExceeded` is a failed run, never
an empty result. No changes to payloads, grants or database schema. See
[incremental dreaming](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#incremental-dreaming).

Only owner event detail exposes the original wording. An interpretation has
one `body`, `created` and `salience` (integer 0–100; initially 50). `assessed`
indicates whether there is a cached score, not an extra content field. A
rebuild preserves the last score while marking it for reassessment.
A card's `body.fields` maps names to paragraphs or null, `citations` maps
known fields to original IDs, `inputs` lists every considered interpretation.
Only current field values in the wire allowlist can enter the connector.

### Per-space lifecycle controls

The base response includes `compaction` with `enabled`, `trigger`,
`target`, `days`, plus counts `archived`, `representatives`, `pinned`. Settings objects
contain only the first four values: one boolean and three integers. Compaction
defaults off; `3 <= trigger <= 1000000`, `1 <= target < trigger`, `0 <= days <= 3650`.

- POST `/compaction` with `{previous,settings}`. Stopping new compactions does not release old groups.
- POST `/compaction/restore` with `{previous}` disables compaction and returns `{restored}`. This releases all archived interpretations without changing card evidence.
- POST `/compaction/pin` with `{memory,pinned,archived_by?}`. Supply the expected representative ID for archived observations. Pinning reopens the pinned member. A pin prevents compaction, not withdrawal or correction.
- Derived rows expose `archived_by`, `compacted`, `pinned`. Use `membership=archived|compacted|pinned` on applicable records views. Stale settings or archive membership conflict (409). Existing owner checks apply. See [lifecycle](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#experimental-lifecycle).

## OpenClaw identity probe

Test only. This and the following two synthetic grants are not operating modes
for a deployed notebook.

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

The independent [active rehearsal](../apps/observatory/tests/synthetic_active.py)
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
   and `relationship` (interaction). The [fixture filter](../apps/observatory/tests/synthetic_memory.py) requires
   a fresh current notebook card and one citation to an exact kept synthetic
   statement per returned field. The same filter applies to Person Card names.

Each scope echoes the full request. Both expirations (Unix milliseconds,
up to one second) must remain valid. The plugin rechecks the route, audience
and current input between reads and before modifying a request copy. No
fallback to a prior directory, earlier injection or cached card.

## Observatory → OpenClaw · separate synthetic grant

Only the disposable [reader](../apps/observatory/tests/synthetic_handoff.py) exposes
`POST /synthetic/v1/read` on a private Unix socket. It is not mounted by the
owner web app. The harness issues a random process-local bearer
for up to two minutes, bound to one space, identity revision and field.
There is no issuance or write endpoint. Send `Authorization: Bearer <token>`
and `Content-Type: application/json`. Body: exactly the flat scope from
[fixture.js](../plugins/openclaw-observatory/fixture.js) plus
`purpose: "synthetic_request_v1"`, at most 1,024 bytes. No user text. Scope
identifies agent, participant, account, session incarnation, channel and model
route. It is not a substitute for host audience proof.

Successful response: `{scope, expiresAt, cards}` with `Cache-Control: no-store`.
Expiry is Unix milliseconds, at most one second and no later than grant expiry.
`cards` is empty or `{person: <one reviewed current preference>}`. Use the same verbatim
citation filter as the active fixture. Recheck on each read. A changed
identity, invalid scope or revoked/expired grant yields an empty 403 response.
The [client](../plugins/openclaw-observatory/transport.js) omits context on
failure, redirect, timeout (300 ms), invalid framing, extra fields or replies
over 4,096 bytes. Maximum field length 400 UTF-16 code units; maximum rendered
block 1,800 UTF-8 bytes. Never truncate exceptions or cache a past reply.

The broader four-field [snapshot test](../plugins/openclaw-observatory/tests/bridge.test.js)
and `synthetic_prompt_v1` early control are offline comparisons only. Neither
expands the socket grant. See [limitations](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Openclaw-connector).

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
or duplicate cannot cross scopes. The Inbox returns `scope`.
This scoring sandbox is independent of notebook intake. No sandbox job creates
notebook evidence or authorizes a connector.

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

Before recording a valid ZIP, the exporter also requires training data, unique prompts after whitespace normalization and case folding, valid message and control-token checks, consistent source families, IDs and digests across splits and both size limits. Quoted Unicode line separators are escaped. These are preflight checks, not authority to import.

The importer independently checks message shape, duplicate prompts, source leakage across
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

### Hybrid notebook extension (unreleased)

`dream` and non-incremental `run` default to hybrid (`--hybrid` remains valid).
`--classic` selects the earlier field taxonomy. Bare `--incremental` selects classic;
`--hybrid --incremental` opts into journal-aware reuse. Classic cannot replace an active
journal. Changing the default does not change capture, schedules or providers.
The interpreter also sees eligible journal entries for strict paraphrase checks and grouping; the reflector
selects representatives. No new endpoint. Owner card bodies additionally have
`journal:[{value,citations,verdict}]` (supported or reflection) and `themes`
(mapping slot to a one-based entry number, or with `--semantic-themes`, an
ordered pair `[first,second]` in that revision). A joint theme ends with both
unchanged values separated by one space and cites their ordered, deduplicated
union. No index can back two slots. `theme_status` may additionally show
`duplicate` for a temporarily hidden authored theme. Both journal and links are owner-only,
not embedded. Five nullable foundation keys per perspective are listed in
`FOUNDATIONS`; only assigned `theme_01` through `theme_15` slots appear.
Direct cards additionally accept a single `{"foundation":"..."}` instead of
`{"tentative":"..."}` on an allowed direct field, including an adjusted classic field. Never both. Mentions
accept tentative values only. A foundation is explicitly
owner-authored background, never permission or a remembered event.
Titles are part of the value, not keys. Unknowns, citations, journal and theme
indices never cross the linked boundary. Use a matching connector. A hybrid
perspective's populated JSON map is bounded at 20,000 bytes in addition to the
individual text limits; oversize output fails rather than clipping a rule.

### Cold notebook maintenance (offline)

[Maintenance](../docs/notebook-maintenance.md) accepts stopped, matched schema
20, 21 or 22 trees, not live WALs. `backup` produces the `observatory-cold-v1`
manifest plus both mounts. `validate` checks a disposable copy. `restore`
keeps the schema; `upgrade` supports 20 or 21 → 22. Both require an unused
output path and reset capture plus control generations across spaces. No
normal startup migration or new network endpoint. Journal recovery and
paraphrase selection do not change the serialized card or citation format.

### Embedded WebChat with enriched context

The [coexistence protocol](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/M14-coexistence) does not change the
socket payloads. A nonempty host prepend requires original prompt binding,
matching boundary receipt, a verified human profile and plain source, and an
unambiguous exact suffix. Capture additionally requires the matching host
projection replay. No memory provider, label or visible delimiter can replace
account checks. Exclude prior-turn mention context for enriched dispatches.
