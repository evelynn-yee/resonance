# Observatory notebook connector for OpenClaw

> Memory-first development path: [setup, scheduled consolidation and synthetic example](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first). Off by default; do not enable on a production profile.

## Unified notebook recall (opt-in)

The connector reads from an Observatory notebook over a private Unix socket.
It does not take the memory or context engine slot. **Leave it off if you
cannot send message text to the reader.** Review linked accounts, embedding
and model destinations, and channel audiences before enabling recall.

1. In an isolated local installation, link the OpenClaw agent and partner
   accounts in the space editor. Use the same instance name for Discord and
   WebChat. This is one trusted installation, not a multi-owner boundary.
2. Set `OBSERVATORY_CONFIG`, `OBSERVATORY_DATA`, `OBSERVATORY_INSTANCE` and
   `OBSERVATORY_RECALL=unified` on the reader. Share `OBSERVATORY_LINK_SOCKET`
   (absolute path in a private directory) and a fresh `OBSERVATORY_LINK_TOKEN`
   (32 random bytes in lowercase hex) with the adapter. Never reuse the owner
   password. The reader uses the existing Observatory mounts; it does not
   start a queue or initialize a database. From `apps/observatory` with its
   environment, run:

   ```sh
   python -m uvicorn observatory.linked:factory --factory --uds "$OBSERVATORY_LINK_SOCKET" --no-access-log
   ```

3. Set `allowConversationAccess`, `allowPromptModification` and
   `allowModelRequest` to `true` under `plugins.entries.observatory.hooks`.
   Under `plugins.entries.observatory.config`, use the matching instance:

   ```json
   {"mode":"unified","instance":"studio"}
   ```

   This enables WebChat and verified peer messages. Discord is off by
   default. Add `"discord":"direct"` for DMs only; `"direct-and-guild"`
   also exposes context to model requests for linked guild speakers. Keep
   guilds off for private data. Leave `reviewedProfile` unset for normal
   workspace instructions. Stop the reader or rotate its token to revoke
   installation access. Unlink individual accounts in the owner UI.

### Registration and turn lifecycle

The connector starts with OpenClaw. An omitted mode or `off` registers no
hooks. `unified` requires `instance`. Use the same value on the reader, on
account links and in the plugin. Invalid settings register no hooks.

WebChat requires a matching direct profile and requester. A `sessions_send`
turn must identify the same peer agent and canonical source session at both
hooks. Discord requires the channel's sender, transport, conversation and
route to agree. Link the numeric Discord **user** ID under the `discord`
harness, and link the WebChat profile separately to the same person. Display
names, mentions, room IDs and message text never identify a contact.

Optional [reviewed workspace profile](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Openclaw-connector#reviewed-workspace-profile-optional):
`reviewedProfile` in unified mode projects only explicitly approved, still-present
one-line directives before bootstrap injection for one agent. Off by default.
This changes the prompt for **all bootstrap runs** of that agent, independently
of account linkage. It does not edit files or approve memories. The `agent:bootstrap`
hook filters the eligible workspace `USER.md` copy even when reader settings
are missing. Stopping recall does not undo that filter.

With a configured unified reader:

- `before_prompt_build` records the route and, for WebChat, proof of the
  original prompt. The first request must pass validation within five seconds.
- `llm_input` can attest a WebChat prepend; it cannot authorize a read by itself.
- `before_model_request` rechecks the route and input around each lookup.
  A validated dispatch locks the turn for retries and tool continuations,
  renewing a five-minute window even on a read miss.
- `agent_end` consumes the pending turn even when capture is off. Only a
  successful, still-authorized completion can reach the optional writer.

### What crosses the socket

The request must use the `embedded` runtime, not CLI or native app-server
dispatch. The current user message must be a string or a single text block.
Each eligible request, including a supported retry or tool continuation,
makes one `POST /local/v1/linked` with `{observer,sender,cue}`.
The read deadline defaults to **1,500 ms**. To change it, set `readTimeoutMs`
under `plugins.entries.observatory.config` (integer, 1–2,000 ms). This does
not extend the response lifetime (at most one second from receipt) or the
separate 300 ms capture deadline. No retries or cached fallback on timeout.

`cue` is the current user's text, not a tool result or a previous injection.
The adapter strips a recognized WebChat or Discord timestamp and conversation header, or the
routing prefix of a verified peer message. It skips ambiguous or residual
host wrappers before taking the last 2,000 UTF-16 units for lookup. Header
contents never establish identity or permission. WebChat also requires the
original pre-enrichment prompt. For a host prepend, require the full matching
`llm_input` notification and a stable, plain external human source. Preserve
the prepend on the outgoing copy; never send it or a prior-exchange cue with
that read. See [memory coexistence tests and limitations](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/M14-coexistence).

The adapter may also send `mentionCue`: one immediately preceding human and
assistant exchange, separated by a newline, at most 2,000 UTF-16 units total.
The prior speaker must resolve to the same account pair and route, and both
plain-text messages must match the outgoing request. Embedded WebChat can
insert one host-marked runtime-context message between the reply and the
new question. The adapter skips it only when the host and wire copies agree;
it never sends its text to the reader. This lets “What color notebook would
fit her?” refer to Nell from the last exchange without searching older turns.
An incomplete, projected, mixed-media, ambiguous or overlong exchange is
skipped. Peer-agent turns and Discord turns without explicit human provenance
use the current cue only. The extra cue is for name matching, not semantic
search or capture. The reader may send the
current cue to a configured embedding provider. See the
[wire contract](../../contracts/README.md#unified-observatory-development).

The response is `{scope,expiresAt,cards,memories,mentions,binding?}` within
65,536 UTF-8 bytes, including the optional binding. Scope is the account pair
alone. Standing cards contain only current notebook fields for the
observer, partner and relationship. Each card accepts its five foundation
fields and `theme_01` through `theme_15`. Labels belong inside values, not
in field names. Each learned field is a single `[{"tentative":"…"}]` paragraph.
A starting description or owner display edit instead uses `[{"foundation":"…"}]`;
never supply one on a mention. Supporting citations stay in the notebook.
A linked pair can have no current cards yet (`null`) and still receive
optional context; an unlinked pair gets `null` and two empty arrays, without a binding. Hiding
recall gives the same empty response and skips the embedding call. Up to four
memories carry `{"kind":"interpretation","value":"…"}`
(`value` is at most 900 UTF-8 bytes including its perspective prefix). Up to two
mentions carry `label`, `person` and `relationship`; the two card objects
may be empty. Optional values already present on the
cards, in this request or earlier in the optional data are suppressed by
normalized text comparison, not semantic matching. The optional block uses
at most 8 KiB of remaining space; it never clips standing cards or individual
values. Any other memory kind invalidates the whole response, including its
capture binding. An invalid response, stale scope or timeout contributes nothing.
Only the outgoing user-message copy changes, not tool results, the original
prompt, standing policy or stored history. The host and provider can retain
information, and replies can still echo context.

### Optional observation of successful user turns

**Off by default.** Only with separate authorization for processing and
retaining user text, add `"capture":true` to **unified** config. Supply
`OBSERVATORY_CAPTURE_SOCKET` (a different absolute private socket path) and
`OBSERVATORY_CAPTURE_TOKEN` (a different random 32-byte lowercase hex bearer).
Missing, invalid or reused writer settings disable capture. Check the writer's
own storage, permissions and destinations first. Enable capture separately
in the observer's notebook and allowlist that space on the writer. Hiding
recall or pausing the notebook stops capture. Resuming does not opt back in.

Only an eligible linked human read on an unpaused, opted-in notebook returns
`binding`: 64 lowercase hex digits identifying both link incarnations and the
notebook control generation. This is private correlation data, not a bearer
token. It never goes into the model request. A valid empty result **with** a
binding can still lead to capture. A missing, invalid, expired or failed read
cannot. The first dispatch and every retry must return the same binding;
a later success cannot restore permission for that turn. The writer resolves
both links again under the registry write lock and checks the generation in
the enqueue transaction. Even unlinking and relinking the same account to the
same subject invalidates an outstanding binding.

A successful `agent_end` must match the validated embedded request, session,
route, pair and latest user source. The adapter retains a short-lived binding
and digests, not a copy of the message. By default capture sends `POST /local/v1/observe`
with exactly `{observer,sender,event,text,binding}`: only the current user text
after removing the recognized envelope, up to 800 Unicode characters (skip,
never truncate). No prior exchange, assistant reply, tool data or injected
background. `event` is a 64-digit lowercase SHA-256 digest scoped to the
session and native message ID or run ID. No automatic retry or durable client
queue. Concurrent duplicates and the last 256 positively acknowledged events
are suppressed locally; the receiver deduplicates across restarts. Only
`{"accepted":true}` confirms queue receipt, not retention. A false, missing or
malformed receipt permits a later host retry with the identical observation.
The adapter remembers only digests for up to 256 unconfirmed events. This
in-process check cannot survive eviction or restart. Capture failures do not
affect the reply.

Capture requires `external_user` provenance **and** either a verified WebChat
profile or an explicitly human Discord sender. Discord is separately opt-in.
Missing or unknown Discord provenance, agents, bots, changed or unsuccessful
turns are skipped.
WebChat may save a version-1 replay envelope at turn end. For a plain turn
require exact equality with the saved plain text. For an enriched turn require
the same host message key and the exact pre-Observatory projection verified
at dispatch. In both cases the saved human body must match the original digest.
Other projections are rejected. Account identity does **not** prove a human was at the keyboard;
`agent_end` success does not prove delivery. Do not enable capture for shared
or automated accounts. The adapter cannot detect all human-pasted echoes.

### Optional conversation episodes

Only enable this if you also have permission to store and process **assistant
replies** and correlate turns within a conversation. Use a compatible writer
with `OBSERVATORY_CAPTURE_MODE=episodes` and select **Allow episodes** in the notebook. Ordinary **Allow capture** does not authorize replies. The plugin rejects `episodes:true` unless
`mode` is `unified` and `capture` is explicitly `true`:

```json
{"mode":"unified","instance":"studio","capture":true,"episodes":true}
```

The read is unchanged. The same observation POST adds exactly two fields:

- `thread`: a 64-character lowercase SHA-256 digest of the account pair,
  channel and session key and ID, plus the receiving account and chat for
  Discord. Stable across runs in that session, not across session resets.
  It is correlation data, not an anonymous identifier. No raw session ID,
  session key or run ID is sent.
- `reply`: the final assistant text from the successful `agent_end`, 1–2,000
  Unicode code points. Only a plain string or one unambiguous text block is
  eligible. A tool continuation must match the verified dispatch history;
  intermediate messages and tool data are not sent.

The original human limit remains 1–800 Unicode code points. The **whole**
JSON request must fit in 16,384 UTF-8 bytes. Missing, mixed, hidden, partial,
refusal-marked, projected or otherwise ambiguous replies, changed replay or
overlong inputs skip the entire observation. No clipping, second request or
fallback to human-only capture. A retry after a lost receipt must also match
the original thread and reply. This checks host message structure, not the
meaning of the text or proof of delivery. Visible replies can repeat sensitive
information from context. Omit `episodes` or set it to `false` to keep the
five-field human-only format.

## Offline tests

Run from the Resonance root with Node 24.22.1, OpenClaw 2026.12.14 and the
[Observatory test environment](../../CONTRIBUTING.md). Use existing local
packages. No login, external provider, live profile or Discord connection is
needed. The host exercises start disposable processes on loopback and use a
scripted HTTP recorder. Run them on a trusted test machine.

```sh
export OPENCLAW_ROOT=/path/to/openclaw
scripts/test-openclaw
TEST_UNIFIED=1 TEST_EPISODES=1 TEST_AUTHORITY=1 scripts/test-openclaw
LOSSLESS_ROOT=/path/to/lossless-claw TEST_COEXISTENCE=1 TEST_MEMORY_HOST=1 scripts/test-openclaw
```

The default suite checks plugin registration, verified routes, socket limits,
request-only projection, corrections, withdrawal, capture and episode replay.
Optional switches can be combined:

- `TEST_UNIFIED=1` runs both channel exercises against real disposable notebooks.
  Use `TEST_DISCORD=1` or `TEST_WEBCHAT=1` for just one. Discord exercises
  DMs, guilds, a same-name stranger and a bot through the inbound SDK.
  WebChat starts a loopback Gateway with proxy profiles, owner UI and CLI
  sends, a scheduled turn, a peer agent and a tool continuation.
- `TEST_EPISODES=1` runs WebChat with episode capture and verifies the stored
  final assistant reply against the recorder.
- `TEST_AUTHORITY=1` checks host permissions in eight temporary CLI homes.
  A public marker checks prompt and request access without reading a notebook.
- Set `LOSSLESS_ROOT` to Lossless Claw 1.3.0 for a three-process write,
  compact and resume test. It checks transcripts, SQLite, summaries and
  replay for injected context, with a visible echo and an excluded session
  as controls. Both switches below require this package.
- `TEST_COEXISTENCE=1` checks Active Memory skip and trigger paths, the
  memory-core index with deterministic vectors, workspace instructions,
  request projection and Lossless Claw history through the installed SDK.
- `TEST_MEMORY_HOST=1` runs the WebChat episode exercise with memory-core,
  Active Memory and Lossless Claw together in the disposable Gateway.

See the [connector guide](../../docs/openclaw-connector.md) for deployment limits.
Software: AGPL-3.0-only. Original documentation: CC BY-SA 4.0.
