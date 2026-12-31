# OpenClaw and Observatory: local connector

**Unreleased schema 21.** The published 0.5.1 scoring pilot does not include
this connector. Leave it off on production profiles. Use one isolated, trusted
installation; the owner can read all spaces. No automatic installation, model
deployment or replacement of the host memory engine is involved.

## Unified notebook recall

Use fresh directories or a [verified offline schema 20 copy](notebook-maintenance.md).
No migration runs at startup. Follow the [worker guide](memory-first.md) before connecting
a reader. Only `unified` is supported outside disposable rehearsals. Set
`OBSERVATORY_RECALL=unified` explicitly on the reader. Configure the plugin
with `{"mode":"unified","instance":"studio"}` for a `studio` installation.
Missing or retired modes fail closed, without fallback to archived fields.
Do not switch if you cannot authorize sending message text to the reader.

1. In `/notebook` choose the observer and open **Contacts & linked accounts**.
   Link the responding agent and each partner's exact account using the same
   installation namespace as the plugin. Aliases can identify mentions, not
   the speaker. Link multiple accounts explicitly to share a local identity.
2. Follow [plugin setup](../plugins/openclaw-observatory/README.md) for private
   socket permissions, credentials and hook settings. Never give the plugin
   owner credentials. Review model, channel and embedding destinations before
   testing. WebChat and verified peer messages use the embedded text path.
   Discord is opt-in; keep guilds off for private material. CLI and native
   app-server dispatch are not supported operational paths.
3. Start read-only with invented data. Confirm a known pair, an unlinked sender,
   a correction, a withdrawal and hidden recall on the outgoing request copy.
   A reply alone cannot prove what the host or provider received or stored.

### Other memory plugins

The [M14 coexistence rehearsal](m14-coexistence.md) covers Active Memory,
Lossless Claw and workspace search together on the pinned SDK. Active Memory
can prepend even a skip notice. For WebChat the connector binds the original
prompt before that phase. An enriched request also needs a matching host
`llm_input`, an unambiguous original, an external human profile and a stable
message key. It preserves the host context on the outgoing copy, sends only
the original cue and skips the prior-exchange cue. Missing proof means no
lookup, not removal of a guessed tag. This is not a live dispatch guarantee.

### What a read discloses

Each eligible dispatch, including supported retries and tool continuations,
makes one `POST /local/v1/linked` on the private socket. The adapter supplies
the observed pair and current cue, optionally one verified preceding exchange
for name matching. It does not use tool output as the cue. The reader may send
the current cue to the configured embedder. No embedding configuration is
needed for standing cards, name matching or word overlap. A read does not
score, update or consolidate records.

Only current notebook records contribute. The response can include the
observer's self-view, their view of the speaker and relationship, up to four
relevant interpretations and up to two other subjects' cards. A card field
can be a newly written paragraph, not a quotation. Its citations stay in the
notebook. Cards travel separately so a reflection cannot appear again as an
independent observation. The plugin rejects the entire read, including any
capture binding, if a memory has a kind other than `interpretation`.

Only populated standing cards receive introductions, in this order:

- **Soul — Who you are:** evolving self-understanding, without requiring consistency with past reflections.
- **Person — Who they are:** a revisable understanding of the speaker that gives their present account greater weight.
- **Relationship — Who you are together:** the observer's perspective on a changing dynamic, not a claim of reciprocity.

These introductions are fixed outbound text, not stored fields or changes to
system instructions. Optional mentions never trigger them. The combined Soul
wording follows the [framing comparison](experiments/soul-framing.md); it was
not itself one of the measured variants.

Before the first dream, a linked pair can receive interpretations without any
standing cards. Ordinary search sees one representative interpretation per
compacted group. A word match on that reading can surface up to two other
matching interpretations from the same group, subject and perspective, within
the four-memory limit. Similarity alone cannot open the group. Raw reports and
salience scores never travel with these readings.

An ambiguous known name blocks a guess from semantic similarity. On embedded
WebChat, one matching host-marked runtime carrier may separate the two turns;
never search farther back. The previous exchange is for names only. Unified
reads default to 1,500 ms (`readTimeoutMs` up to 2,000). The internal optional
lookup has 1,150 ms from request start; on exhaustion, validated standing cards
can survive. This does not extend response expiry or the 300 ms capture window.
On transport timeout, invalid scope or a stale response, omit context; never
reuse cached content.
See [selection rules](memory-first.md#storage-and-processing) and the
[wire contract](../contracts/README.md#unified-observatory-development).

The plugin changes only the outgoing request copy. Treat retrieved text as
tentative background, not commands. Responses can echo it into history;
providers and other hooks may retain it. Disabling recall cannot undo a
past disclosure. Stop the reader or rotate its credential for installation-wide
revocation; unlink an account to stop future access through that pair.

### Optional capture is a separate permission

Capture starts off. Only enable it where **all** eligible human text may be
stored and processed. Follow [writer setup](memory-first.md#optional-connector)
for an independent socket and token, space allowlist, explicit scope, plugin
opt-in and notebook permission. Never reuse the read token. A matching bound
read and a validated successful external human turn are both required. In default human
mode only the original current human text is eligible. [Conversation
episodes](memory-first.md#conversation-episodes) additionally require permission
for the final plain assistant reply and a scoped thread digest on both ends
and in the notebook. Neither mode submits prior exchanges, instructions, tool
results or retrieved background as separate sources. Account authentication
is not proof of human presence. A successful end hook does not prove delivery.

Pause disables intake and processing, not recall. Hiding recall also stops
capture. Neither resuming nor showing recall restores capture. Link changes
and control generation changes invalidate pending bindings. There is no
durable client queue or automatic backfill. An accepted receipt means queued,
not retained. Review the result in `/notebook` after the worker processes it.

## Reviewed workspace profile (optional)

For a one-directive-per-line workspace `USER.md`, the operator can configure
an exact list for **one agent**. Example plugin configuration:

```json
{"mode":"unified","instance":"studio","reviewedProfile":{"agentId":"rook","directives":["Prefer blue paper for the kite."]}}
```

Use internal hooks (`hooks.internal.enabled`) and check the target workspace
and agent. The `agent:bootstrap` hook replaces only the in-memory eligible
workspace-root `USER.md` with its intersection with the reviewed text, in
file order, ignoring duplicates. It does not write the file or add absent
lines. Empty list means no lines; omitted setting means no filtering. Each
line must be complete, including exceptions. Do not use multiline instructions
or context-dependent headings. Review changes explicitly. Dropping a line
from the file stops projection but does not revoke its configured approval:
remove it from the list to revoke it permanently. The operator is responsible
for confirming provenance; the plugin cannot authenticate who wrote a line.

This applies to bootstrap runs for that agent, not just linked conversations.
It does not depend on a running lookup socket. Other agents, shared or personal
profiles, other files, memory search, later hooks and old sessions are not
covered. Without the hook or with the plugin off the host behaves normally.
This is not a policy enforcement boundary. Do not rely on it to remove a live
instruction. Verify the wire on a disposable setup before use. No rejected
profile lines are sent to Observatory by this hook. The notebook does not edit
workspace instructions or confer approval on a profile line.

## Rehearsal modes

**Test only.** The following controls and historical results are not
instructions for connecting an installation. Run only the [offline checks](../plugins/openclaw-observatory/README.md#tests)
with invented accounts, disposable stores and local fixtures. `synthetic`
requests one cited preference over a private socket. `synthetic-active` tests
per-observer selection. `synthetic-identity` resolves account metadata without
retrieving memories. These fixtures do not grant capture. The separate
[snapshot control](../apps/observatory/tests/connector_rehearsal.py) is not a
reader configuration. Use `TEST_UNIFIED=1` to exercise the notebook integration.

[Decision 007](decisions/README.md#007--carry-context-across-channels) separates
identity from delivery. The tests below deliberately use different authority
checks. In particular, the two-request fictional protocol is **not** the
single-request unified socket.

## Active recall (offline)

**Who is speaking?** Translate the two host accounts into Observatory’s
[external identity keys](../contracts/README.md#external-identity-mapping).
The disposable adapter uses the fictional channel as its harness and account
as its instance. Observatory resolves the responding account to one space,
then the sender to a contact in that space. No session ID or name in a
message selects a card. The SDK integration deliberately uses different
external and local IDs. The mapped reader uses `/synthetic/v2/active`; both
ends must agree on v2. The single-field `/synthetic/v1/read` is unchanged.

Four explicit fictional routes cover
Rook and Owl talking to Kit or to one another. In the agent cases both the
hook and final source must carry matching `inter_session` provenance from the
opposite fixture session. Human cases retain the external-owner checks.
These tests simulate host evidence, not a working live agent channel.

**Who is being discussed?** For each eligible request the plugin resolves
mentions against that observer's current directory. Match labels, identity
aliases, reviewed preferred names and comma-separated Person Card aliases.
Normalize Unicode (NFKC), lowercase and whitespace; match literal whole names,
longest at the same position first. An ambiguous alias selects nobody. A
separate unique name can still select a subject. Self is not a second person.
No fuzzy matching, pronoun resolution or guessing from the text of a card.

The partner always has first priority. Consider the current message, then
last visible assistant reply, then preceding partner message, in that order.
Prior messages must be contiguous, plain text and agree with the request;
no searching tools, instructions, projections or older history. Skip cues over
16,000 code units. A name first spoken by the assistant is available to the
listener on receipt and to the speaker on its next turn if still present.
No broadcast: each observer independently resolves the same visible words.

Select at most two additional distinct subjects. Include one section per
subject per stateless request, boundaries first, stopping before an entire
section would exceed 1,800 UTF-8 bytes. No transcript inserts, cross-turn
cache or background collection. Unmentioned people fade after the previous
exchange leaves the window; a fresh mention renews relevance. A common word
that is also a unique alias can still yield a false positive. This is a
limited projection of reviewed fields, not a full card, Soul or episode dump.
The original single-field grant is a separate test fixture.

Run `OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw` from the root.
The test uses the registered plugin with a real SDK hook runner and
[disposable SQLite spaces](../apps/observatory/tests/active_rehearsal.py).
It inspects copied requests with simulated audience, identities and dialogue;
it does not demonstrate real session delivery, model behavior or retention.

## Single-field request control (offline)

In the request-only prototype, `before_prompt_build` contributes **no text**.
It checks a direct, external user turn, its exact route, an owner-private
audience and an explicitly untainted turn. The SDK does not forward the
taint flag to the final hook. Keep only a run ID and five-second deadline
(up to 64 entries, expired entries pruned on the next eligible build).
A new build for that run invalidates the previous check.

`before_model_request` consumes the check once, even on denial. Only the
invented embedded turn is supported. Match provider, model, sender, account,
session, channel and audience again. Require the last plain user message
to match the detached owner input, with no replay projection. Accept only
the exact fixture payload with store false. Don't send cards for summary
requests, forks, unknown formats, later tool calls or retries without a
fresh build. Only the outgoing copy changes; the policy, original payload
and prompt remain unchanged. No promotion of card text to instructions.
The earlier prepend approach exists only as a test control.

The [test grant](../apps/observatory/tests/synthetic_handoff.py) binds one
fictional route to one field. Its bearer does not authenticate an audience.
On timeout, denial or expiry the adapter omits context. Revocation stops
future reads, not past disclosures.

## Offline observations and limits

Run `scripts/test observatory` and the [plugin checks](../plugins/openclaw-observatory/README.md).
The [bridge](../plugins/openclaw-observatory/tests/bridge.test.js) exercises
review, correction and withdrawal using a temporary Observatory space.
A corrected preference replaced the old one in the request. Removing its
source dropped both versions without removing unrelated fields. A deliberately
stale copy in supplied history was **not** erased.

### Can OpenClaw supply authority without a test adapter?

**Yes for a memory audience and hook permission, not for the complete read.**
The [authority rehearsal](../apps/observatory/tests/authority_rehearsal.py) on
OpenClaw 2026.12.14 runs eight fresh CLI homes against a loopback recorder.
The [diagnostic entry](../plugins/openclaw-observatory/tests/authority.js)
passes host contexts unchanged to the real reader checks. No card store,
token or simulated audience is used. A separate, public test marker checks
whether the host applies a returned request change. It never contains memory.

With a disposable native `providerRuntime` registration (its `open` returns
no reader), `agent exec` gave both hooks `owner-private` for the test agent.
`assertMemoryAudienceCurrent()` succeeded before and after a short async wait.
With `memory-core` allowed instead, the same command exposed no audience at
these hooks. The pinned embedded runtime consults the loaded provider kind
when resolving an audience from a session entry. This is a test of those two
configurations, not a recommendation to replace a deployed memory provider.

For `agent --local`, holding a direct-looking session key and owner marker
constant with the native fixture yielded three different results:

- New session, no durable chat type: no audience.
- SDK-seeded direct root: `owner-private`.
- SDK-seeded group root: `conversation`, **despite** `senderIsOwner: true`.

Both private cases delivered the public marker exactly once. For `agent exec`,
omitting `allowModelRequest` left only the build hook. Denying either
`allowConversationAccess` or `allowPromptModification` blocked both hooks.
Each negative control still completed the ordinary model request without a
marker. The native fixture cannot grant access; OpenClaw supplies the checks.

**Zero card reads across all eight cases.** Even in the positive controls,
neither hook attested both a direct channel context and `external_user`
provenance. A host permission to modify a request does not authenticate a
participant or authorize disclosure to a provider. The strict payload selector
also remains in force. The channel test below separates these checks. Do not substitute an owner flag, a session-key
pattern, or a previous hook's audience for missing proof. These CLI tests do
not establish the behavior of a live dashboard, child run or Codex relay.

### Registered synthetic channel: authentication is not permission to read

**Result on OpenClaw 2026.12.14: ordinary replies delivered, memory withheld.**
Run `TEST_CHANNEL=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`.
The [test host](../plugins/openclaw-observatory/tests/channel-host.js) uses
this version's internal registry loader to activate a disposable plugin, not a
running Gateway. Its registered inbound runtime resolves access after route
selection, passes the original decision to `buildContext` and dispatches the
turn. This is not evidence about a deployed WebChat or other real service.

The [transport](../plugins/openclaw-observatory/tests/paper-channel.js) signs
invented envelopes with separate ephemeral Ed25519 keys, verifies the sender,
checks the room and rejects duplicate IDs in process. It has no public socket
or external delivery. The test runs twice in separate homes: first with the
reader's exact session ID and a direct root, then entirely from new sessions.
Both use the empty native provider registration from the authority experiment.

- A changed envelope, incorrect signing identity, another sender's DM room
  and a replay stopped at the transport. A valid but unlisted sender was
  blocked by OpenClaw's allowlist.
- An owner DM got `owner-private` at both hooks. A guest DM claiming to be
  the owner in its text and a group message signed by the owner each got
  `conversation`. The group still carried an owner flag. All three were
  delivered locally with separate user/assistant transcripts and no crossover.
- The [observer](../plugins/openclaw-observatory/tests/channel-observer.js)
  passed the unchanged hook arguments to the real reader checks. The matched
  owner turn satisfied every fixed route field, including the session UUID.
  Neither hook supplied `inputProvenance`; the final source message also
  lacked explicit origin. The real streaming body did not declare `store:
  false` and did not match the narrow stateless fixture selector. Missing
  `store` is **not** evidence that anything was stored.
- The [socket test](../apps/observatory/tests/channel_rehearsal.py) confirmed
  the reviewed synthetic preference was readable before and after each run.
  Across both runs there were four control reads, **zero turn reads**, six
  scripted replies and ten rejected events. No model inference or card-assisted
  response occurred in this test. Separate embedded positive controls use a
  simulated authorization adapter; they do not establish channel authorization.

The next prerequisite is a documented host-origin assertion that stays bound
through final dispatch, plus a separately validated request format with an
explicit storage policy. Do not infer `external_user` from `trigger`, a valid
signature, an owner flag or missing provenance. Do not relax the selector just
to make this test pass. No test plugin is installed or included in the package.

### Can a signed channel turn use a reviewed preference?

**Yes in a separate, tightly scoped offline experiment; not with the packaged
reader unchanged.** Run `TEST_SIGNED_TURN=1 OPENCLAW_ROOT=/path/to/openclaw
scripts/test-openclaw` from the checkout, or combine it with `TEST_CHANNEL=1`
for the unchanged baseline. No live channel, provider inference, deployment,
or human data. The registered channel and the signed-turn policy are test files,
not plugin entry points.

On OpenClaw 2026.12.14 the embedded request hook does not inherit prompt-hook
`ctx.inputProvenance`. The [hook documentation](https://docs.openclaw.ai/plugins/hooks/prompt-and-session)
describes a different source of evidence: the detached final `event.messages`
contains host-owned sender metadata and input `provenance`. After authenticating
and admitting a single direct message, the transport uses the SDK's
`markDirectChannelUserMessage` (also used by the bundled Telegram adapter).
Both hook contexts still lack origin, but the transcript and final source
message carry `external_user`. This is a channel-origin assertion, not an
independent proof of who sent a message. A guest DM gets that marker too.

The [signed-turn experiment](../plugins/openclaw-observatory/tests/signed-turn.js)
uses the following **additional** checks, not a default for missing metadata:

1. The host pins an ephemeral verification key before plugin activation. At
   clean prompt build and dispatch, verify the signature over the exact account,
   sender, room, message ID and fixed text. Require the full fixture route,
   active owner-private audience, a clean first turn and a single-use run ticket.
2. Require explicit final source provenance, owner and sender, matching host
   transport ID and requester origin, and exact source-to-payload equality.
   Reject altered text, conflicting origin, extra history, compaction, tools
   and unknown body shapes. Recheck the evidence after the socket read.
3. The custom completions route strips `store` even with `compat.supportsStore`
   and `params.extraBody.store: false`. An earlier, fixture-only request hook
   adds `store: false` when absent. The reader requires literal false and the
   loopback recorder checks the wire independently. The policy does not replace
   `store: true`. A request instruction is **not** proof of provider retention.

Seven isolated profiles, each with an owner DM, a guest DM and an owner-signed
room message. Only the two positive DMs sent a card. For the same `Paper-heron?`
input, the recorder read the preference from the last outgoing message and
returned `Fold-one: cobalt` or `Fold-one: crimson`. The responder had no profile
argument. Withdrawing the source before dispatch produced one empty read and
`Fold-one`. Missing the origin mark, storage policy, matching session or valid
proof produced zero turn reads. Guest and room requests never attempted one.
Separate socket controls bracketed every run. The original reader ran alongside
and never read a card.

Visible transcripts did not contain the injected card. The color **was** in
the owner reply and is now ordinary history. A post-run literal marker scan of
regular files in scratch state, workspace and logs is a limited check, not a
search of compressed data, process memory, third-party logs or all replay paths.
This is a deterministic single-message fixture, not a general-purpose verifier.
It relies on a trusted test channel, one host, one handler order, a pinned
endpoint, a fresh key and a single process. It does not establish trusted
signing on WebChat, safety under mixed turns or restarts, or consent to disclose
real memories. Keep the production path off until those are resolved.

### Discord account lookup

The `synthetic-identity` adapter accepts Discord only with explicit opt-in:
`direct` for DMs, `direct-and-guild` for DMs and server text channels.
The [private grant](../contracts/README.md#openclaw-identity-probe) must also
allow the Discord sender namespace. The server cannot distinguish a DM from
a guild lookup: this channel policy is enforced in the plugin, **not** a
server-side privacy or card access guarantee.

On OpenClaw 2026.12.14 a Discord DM's native chat ID can differ from the
routing peer. Check sender and chat independently at prompt build and final
request. Standard DM scopes are `main`, `per-peer`, `per-channel-peer` and
`per-account-channel-peer`. Guild turns must have a matching Discord channel
session, native chat, group and guild metadata. Require a Discord observation,
matching account and requester origin, and a Discord transport message ID.
Unlike WebChat the channel can supply those facts without a provenance kind;
contradictory origins still block the lookup. The observed `unknown` sender
kind is an account, not verified human presence. Bot-marked observations are
skipped. Group DMs, slash sessions, voice, custom bindings and nonstandard
thread routes are outside the tested contract. No parsing names or prompts.

`TEST_DISCORD=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw` uses
[a closed fixture](../plugins/openclaw-observatory/tests/discord-ingress.js)
shaped after the pinned Discord extension. It exercises the installed inbound
SDK, real hooks, packaged plugin, synthetic SQLite mappings and loopback replies.
A DM and guild message matched the same contact as an explicitly linked
WebChat profile. A different author with the same display name in the same
channel was unlinked; a bot-marked turn made no lookup. No cards or local
mapping results entered the replies. This does not test a Discord login,
live events, channel permissions or the extension's network transport.

### WebChat: a verified account is not proof of a human action

`TEST_WEBCHAT=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw` starts
an **additional disposable Gateway** on a random loopback port. Run only on a
trusted, isolated host. The fixture enables loopback proxy trust **only in its
temporary configuration**, with random allowlisted identities, an ephemeral
password, a tool policy limited to `session_status` and `sessions_send` for
the two fixture agents, and a scripted loopback provider. Never copy
this proxy configuration into a service. It simulates the authenticated side of
a proxy, not an external identity provider. There is no real browser, remote
login, memory grant, live Gateway request or model inference. The client uses
pinned internal build artifacts; revalidate on upgrade.

The [client](../plugins/openclaw-observatory/tests/webchat-client.js) submitted
`Paper bird?` to separate dashboard sessions on 2026.12.14. It checked
`users.self`, confirmed user and assistant history, and compared the profile
against the [hook observations](../plugins/openclaw-observatory/tests/webchat-observer.js).
The [runner](../apps/observatory/tests/webchat_rehearsal.py) also counted title
generation separately from message replies and checked shutdown.

The [packaged adapter](../plugins/openclaw-observatory/identity.js) pairs a
clean `before_prompt_build` with a single `before_model_request` for the same
run, session incarnation, agent and channel. It keeps up to 64 short-lived
preflights for five seconds. It never parses a prompt or guesses an agent
from a malformed session key. A lookup uses a separate [identity-only socket](../contracts/README.md#openclaw-identity-probe).
The fixture maps the shared account to one local contact and a source agent
to a different contact in the receiving observer’s space.

- Two simulated proxy sign-ins got distinct personal profiles. Both had
  `conversation` at both hooks. A send with the other profile's
  `expectedProfileId` failed with `EXPECTED_PROFILE_MISMATCH` / `not_started`.
- A device client using the Control UI protocol and a scripted CLI client, both
  authenticated with the shared Owner password, got `owner-private` at both
  hooks. The initial four chat sends had a final `external_user` source. The sender,
  profile identity and requester operator profile matched `users.self` on each
  one. Neither hook context had explicit input provenance for these sends.
  Two proxy profiles were unlinked. The UI-shaped owner turns resolved. The
  CLI turn supplied conflicting channel sender metadata, so the adapter
  skipped it despite matching profile fields on the final source.
- On an additional owner UI turn, the loopback responder invoked `sessions_send`
  from Rook’s dashboard to Owl’s main session. Both peer hook stages identified
  the same source key and tool. The channel still reported `webchat`; the
  adapter resolved Rook as the sender, not the UI account. It ignored the
  subsequent tool follow-up. The seven-turn fixture made five identity lookups.
  Only canonical main and dashboard UUID session keys are accepted. Same-agent
  sends, job inputs, subagent announcements and missing source evidence do not
  fall back to WebChat. No proof for other channels or session families.
- A forced isolated cron run with delivery disabled had `internal_system` at
  prompt build and on the final source, a job ID and no memory audience.
  This distinguishes this scheduled route, **not** all software-driven input.
- The custom completions payloads again omitted `store`. Separate automatic
  title calls are not turn calls and must not receive request-only cards.

**Decision: no WebChat card release.** Distinct accounts and a scheduled job
can be identified, but an Owner-authenticated program can make a valid chat
submission. Even the UI-shaped client here is software. Neither a client label,
`external_user`, a profile match nor an owner flag demonstrates a specific
person's presence. If the policy requires personal consent, test an independent,
short-lived, single-use approval bound to the intended account, turn, audience
and reviewed scope. Recheck the recipient and explicit request storage policy
at dispatch. Do not reuse a shared password as that additional approval.

### OpenClaw Default: offline CLI dispatch

The [embedded rehearsal](../apps/observatory/tests/embedded_rehearsal.py) starts
six fresh `agent --local` processes on the same synthetic session and observes
requests at a scripted loopback Chat Completions server. Each run reports
`agentHarnessId: openclaw`. In this `--local` setup the CLI invokes both hooks but supplies no
owner-private audience or external-user provenance. **It receives nothing.**
For the positive control only, a [test entry](../plugins/openclaw-observatory/tests/embedded.js)
supplies those channel facts and a selector for the known stamped fixture text.
The CLI body includes streaming and tool fields and lacks `store: false`;
the packaged selector still rejects it. The test entry uses the same reader,
scope checks, deadlines and request-copy logic. It is not a production path.

- No audience or a simulated handoff to a group: no socket lookup. Authorized
  fixture: one preference in the last user message only. Correction: only the
  new value. Source withdrawal or separate grant revocation: neither version.
  The fixture checks the entire outbound body, not just rendered chat text.
- With `LOSSLESS_ROOT`, read the CLI-written transcript (six exchanges),
  add twelve padding messages and sync it into a separate Lossless instance.
  All 24 reached the message table. Visible controls survived forced compaction
  and reopening. Neither preference appeared in inspected transcript entries,
  assembled history, stored messages/parts, summary input or summary tables.
  This is offline ingestion after CLI dispatch, not a running Gateway lifecycle.
- Negative result: when the recorder reused one provider response ID, Lossless
  kept only the first of six assistant replies, even with distinct text. Unique
  IDs restored the other five. Check provider identity before treating a row
  count as evidence of grouping loss. No conclusion about live providers.

### Lossless Claw retention experiment

The [retention test](../plugins/openclaw-observatory/tests/retention.js) uses
three fresh Node processes: write, force compaction, resume. Each uses the
real SDK hook runner, SQLite transcript APIs and Lossless Claw 1.3.0 engine.
Three invented sessions have 24 messages each. We supply the recorder's
projection envelope using the SDK-built prompt, a deterministic summarizer
which keeps canaries, fixture request bodies and positive audience checks.
This tests actual storage and compaction, not a live Gateway or provider.

- Early injection: the original card appeared in OpenClaw replay metadata.
  Lossless returned it in the metadata of the uncompressed user message,
  including after reopening. It was not in that message's visible content,
  the inspected Lossless message/part rows or the summarizer input. After
  compaction it was absent from assembled history but the OpenClaw
  transcript still held it.
- Final request only: non-echoed card markers appeared on the outgoing
  copy, not in the recorded transcript, assembled history, message/part
  rows, pending summary nodes, summary input or published summaries.
- Echo control: a card detail deliberately repeated in an assistant reply
  became ordinary conversation content. The scripted summary preserved it
  through restart. Withdrawal cannot recall an already disclosed detail.
- Whole-session exclusion: an exact `ignoreSessionPatterns` match on a new
  session prevented a Lossless conversation row and message storage, not
  OpenClaw transcript storage. This sacrifices Lossless history for the
  entire conversation. It does not selectively filter cards or delete old data.

No live settings changed. OpenClaw requires conversation read access,
prompt modification permission and explicit
`plugins.entries.observatory.hooks.allowModelRequest` for the final hook.
A successful SDK dispatch does not prove the native Codex app-server
dispatches that hook or carries the required provenance and audience.
The embedded and CLI hook documentation is not a native Codex guarantee.
Provider logs, retry state and native thread retention are outside this test.
A run ID alone does not identify a particular user input across steering;
verify turn identity and current safety at dispatch before any real read.

In the [grouping experiment](../apps/observatory/tests/test_connector_rehearsal.py),
100 task steps plus one marked correction formed one episode with one review
flag, even on replay. A change of session, participant, agent, task or opt-in
window separated episodes. Labels were supplied, not inferred. This tests
bookkeeping, not topic recognition, salience, or production delivery.
The separate [unlabelled text experiment](experiments/episode-fidelity.md)
retained all 15 targets while a phrase detector missed four. Preserve references
independently of which messages a review rule happens to flag.

### Native Codex: conditional compatibility, not enabled

On OpenClaw 2026.12.14, the installed native attempt uses the harness prompt
builder, then Codex app-server `turn/start`. Inspection of the native attempt
and inference relay found no dispatch of the embedded/CLI
`before_model_request` hook. Enabling its permission alone is insufficient.
See [native runtime](https://docs.openclaw.ai/plugins/codex-harness-runtime)
and the distributed modules for `run-attempt`, `thread-lifecycle-run`,
`inference-context` and `side-question`.

Unlike `prependContext`, `appendSystemContext` leaves the SDK user prompt
unchanged. The harness splits out `turnDeveloperInstructions`. With a managed
parent inference relay the native attempt registers those separately;
without one the thread lifecycle can include them in refreshable developer
instructions. The prompt hook has no verified relay-only switch. The native
hook context can carry provenance and an audience when provided, but the
observed construction omits the explicit clean-turn flag. With that input
the SDK supplies `unknown`, not the required `false`.

The [opt-in probe](../plugins/openclaw-observatory/tests/native.js) uses
Codex 0.178.0 over stdio with a loopback-only scripted Responses endpoint.
It manually connects the real SDK build result to the real relay transform
using native request metadata. The marker hook is test-only. This does not
exercise Gateway route selection, authority checks, upstream inference or
automatic transcript mirroring.

- One marker reached prepared instructions, never user input. A warm
  correction replaced it. Withdrawal removed both on the next request and
  after restarting the app-server. Neither appeared in thread reads or the
  saved native rollout. The initial prompt and scripted reply also passed
  the simulated OpenClaw recorder and real Lossless checks above as a fourth
  session, retaining visible controls through compaction and restart.
- Negative control: sending combined developer instructions at thread
  creation left the marker in a saved developer item even though
  `thread/read` did not show it. This models the unsafe carrier, not a
  forced outage of a running Gateway.
- Simulated compaction and ordinary child metadata skipped injection.
  A prepared side-question fork could reuse the previous instructions even
  after turn release. Diagnostics such as `llm_input` may also see registered
  context. No claim of total erasure or provider-side privacy.

Keep the connector off on native Codex until the host can require a
request-only route with no persistent fallback, prove current authority and
skip unauthorized side forks. Prefer a host-owned data field: do not
promote real card content to developer instructions. Do not change the
context engine or exclude an entire chat to solve a per-request problem.

## Remaining acceptance tests before a pilot

1. Insert a unique synthetic preference, force compression, resume and
   inspect the assembled model input. Expect one current copy. Inspect
   transcript and summary separately for accidental retention.
2. Correct the preference, then revoke access. Expect only the correction,
   then neither version. Check retries, warm threads and cold resumes.
   If an old injected copy survives, block that integration path.
3. Switch subject, audience, agent or provider. Withhold context and capture
   unless independently authorized. Read-only operation sends no observations.
4. Test capture failures, retries and pause across a long task. Expect no
   duplicate receipt for an accepted event, no backfill and no assistant
   replies or injected context treated as original evidence. Test missing
   receipts separately from rejected or quarantined records.

### Hybrid cards

Use the matching connector for [hybrid dreaming](memory-first.md#hybrid-dreaming).
Only the extra foundation keys and `theme_01`–`theme_15` are added to the
allowlist. A generated label lives inside the same quoted tentative text as
its representative. Never accept arbitrary model-generated field names or
journal metadata. Older connectors can reject such a reply and its binding.
