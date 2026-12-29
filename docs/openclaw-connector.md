# OpenClaw and Observatory: offline connector prototype

The [plugin](../plugins/openclaw-observatory/README.md) is off by default.
Its one invented route has a built-in fixture, not a network client. The
[rehearsal](../apps/observatory/tests/connector_rehearsal.py) tests snapshots
from a disposable space instead. No live collection, provider calls or changes
to the context engine. The design below extends beyond the prototype.

OpenClaw knows who is present and where a reply is going. The plugin checks
permission, supplies context and transports eligible turns. Observatory owns
selection, storage, corrections, interpretation and reflection. Its current
reflection queue suggests work; scheduling that work is a separate decision.

## Two independent permissions

Default both to off. Bind each to a verified agent, account, conversation,
participants, private audience and purpose. Recheck before use and dispatch;
missing proof, handoffs or changed audiences stop access. Never infer scope
from a title, message, user-role label or session key alone. Exclude groups,
jobs, delegated runs and relayed messages from this pilot.

- **Read:** authorize a particular model route to use bounded context for
  this reply. Do not send the conversation to obtain it. A work session can
  use an approved communication preference without contributing evidence.
- **Send:** explicitly opt in a private conversation for future exchanges
  only. Allow pause and resume without backfill. For mixed conversations,
  consider a separately authorized, previewed selection instead of enabling
  the whole session. Neither the model nor a relevance score can opt in.

## Read first: pin the slot, not a copy

In the second prototype, `before_prompt_build` contributes **no text**.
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

No model-based search on every turn. Later, compare this with one optional
focused read under the same permissions. Start with a constrained focus,
not free text from the conversation.

The [existing relationship reader](../contracts/README.md) prohibits
forwarding; its bearer does not authenticate the audience. Use a fake
projection in the first harness test. Before real injection, define a
separate provider-bound grant and test both ends, including fallback routes.
No implicit Person or Soul access. On timeout, denial or expiry omit context,
never reuse a stale copy. Revocation stops future reads, not past disclosures.

## Later: send exchanges, not reconstructed prompts

Asynchronously send only the original visible user text and final visible
reply, with speaker, event time and stable source identifiers. Reconcile
settled success and delivery; an `agent_end` attempt alone proves neither.
Skip uncertain turns. Deduplicate retries by source identity at Observatory.
Never send tool traces, instructions, retrieved notes or compressed history.
Treat generated echoes as dependent evidence, not corroboration.

Group related turns into episodes in Observatory. Test whether many routine
steps in one task swamp a single change of preference. Repetition within
one episode is not independent support. Keep a correction eligible even if
the rest of the exchange is mundane.

## Offline observations and limits

Run `scripts/test observatory` and both [plugin checks](../plugins/openclaw-observatory/README.md).
The [bridge](../plugins/openclaw-observatory/tests/bridge.test.js) exercises
review, correction and withdrawal using a temporary Observatory space.
A corrected preference replaced the old one in the request. Removing its
source dropped both versions without removing unrelated fields. A deliberately
stale copy in supplied history was **not** erased.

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

## Remaining acceptance tests before a pilot

1. Insert a unique synthetic preference, force compression, resume and
   inspect the assembled model input. Expect one current copy. Inspect
   transcript and summary separately for accidental retention.
2. Correct the preference, then revoke access. Expect only the correction,
   then neither version. Check retries, warm threads and cold resumes.
   If an old injected copy survives, block that integration path.
3. Switch subject, audience, agent or provider. Withhold context and capture
   unless independently authorized. A read-only work chat sends zero turns.
4. In a later capture rehearsal, replay failures, retries and a pause across
   a long task. Expect one copy per eligible delivered exchange, no backfill
   and no promotion of generated context into new evidence.
