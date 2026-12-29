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

At prompt assembly (OpenClaw's `before_prompt_build`), check
scope on each eligible turn. Supply a small current view as fallible data,
not system instructions or a transcript entry. It can be empty. Rebuild
after compression or resume; never rely on the summary to keep it alive.
No model-based search on every turn. Later, compare this with one optional
focused read on explicit recall or ambiguity, under the same permissions.
Start with a constrained focus, not free text from the conversation.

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

Run `scripts/test observatory` followed by
`OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`. The SDK runner and
prompt builder are real; registration capture, positive audience grant, route
metadata, clockwork story and summary are fixtures. The no-authority case
uses the SDK context unchanged. Unproven audience means no contribution.

The reviewed preference changed from one question to two options. Removing
the source dropped both versions while keeping other fields. Rebuilding the
same clean prompt with a summary supplied one context block per build. A
deliberately stale history entry remained stale: the plugin does not control
host history. This does not establish whether a real host persists an injected
block. No model saw these prompts.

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
