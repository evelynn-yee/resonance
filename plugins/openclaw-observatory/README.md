# Observatory · development OpenClaw connector

> Memory-first development path: [setup, scheduled consolidation and synthetic example](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first). Off by default; do not enable on a production profile.

## Unified notebook recall (opt-in)

`unified` is the only mode for reading an Observatory notebook. The plugin
rejects the retired `linked` and `cards` settings. It does not migrate manual
cards or fall back to the old library. **Leave it off if you cannot send
message text to the reader.** Review linked accounts, embedding and model
destinations, and channel audiences before switching.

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

The manifest activates the plugin at startup, but an omitted mode or `off`
registers no hooks. The entry point also checks combinations that the schema
alone accepts: `instance` is required for `unified` and `synthetic-identity`
and must be omitted for the other synthetic modes. Only those two modes with
an instance accept `discord`. Only `unified` accepts `capture:true`. A rejected
combination registers no hooks.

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
that read. See [M14 evidence and limitations](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/M14-coexistence).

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
observer, partner and relationship. Each learned field is a single `[{"tentative":"…"}]` paragraph. A direct starting description or owner display edit instead uses `[{"foundation":"…"}]`; never supply one on a mention. The wording can be new; its supporting
citations stay in the notebook. A linked pair can
have no current cards yet (`null`) and still receive optional context; an
unlinked pair gets `null` and two empty arrays, without a binding. Hiding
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

## Offline controls (test only)

Disabled by default. Do not install on a live Gateway. The `synthetic` mode
only accepts one invented direct conversation and a fictitious embedded
model route. Only a private Unix socket; no capture, transcript writes, tools, inference or
reflection. It does not own the memory or context engine slot.

The three synthetic modes register only `before_prompt_build` and
`before_model_request`. Each eligible build authorizes at most one request.
The prompt hook checks eligibility but contributes no content. The final
request hook can add a reviewed synthetic preference to a copy of a matching
request. The three synthetic modes require `OBSERVATORY_REHEARSAL_SOCKET` and
`OBSERVATORY_REHEARSAL_TOKEN` in the disposable process. No default reader. There is no fallback to early injection. This is not a working
native Codex route or a claim that a provider retains nothing.

`synthetic-active` is a separate read-only experiment for fictional Rook,
Owl and Kit. It matches the direct partner first, then up to two other people
named in the current message, the immediately preceding visible assistant
reply or the matching user message before that reply. Each observer gets only
its own view. See [selection rules and limitations](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Openclaw-connector#active-recall-offline)
and the [socket contract](../../contracts/README.md#active-recall-synthetic-only).
The default test command includes a disposable two-space SQLite → socket →
plugin → SDK request test. The channel metadata and grant are simulated.

`synthetic-identity` is an **identity-only** adapter, not a card reader.
In a disposable Gateway, the test sets `{"mode":"synthetic-identity","instance":"studio"}`.
Use one stable namespace per installation, not a session key. It translates
host-provided WebChat profiles and direct `sessions_send` sources into
[Observatory account pairs](../../contracts/README.md#openclaw-identity-probe).
WebChat and peer sends support only `main` and canonical dashboard UUID session addresses.
A successful lookup reports `linked` or `unlinked` at debug level, not IDs.
No changes to model requests, no identity creation or fallback to name matching.
Missing or inconsistent evidence, cron and unsupported sources are skipped.
This mode is separate from `synthetic-active`; no live memory release.

### Discord account lookup (offline only)

Discord is **off by default**. For the `synthetic-identity` test, set `discord` to
`direct` for individual DMs or `direct-and-guild` to include guild channels.
For example, the [offline test](../../apps/observatory/tests/discord_rehearsal.py)
uses `{"mode":"synthetic-identity","instance":"studio","discord":"direct-and-guild"}`
and a grant explicitly allowing the `discord` / `studio` sender namespace.

In the test space, link `openclaw` / `studio` / Agent / `rook` to the Soul
Card. Under **External identities** on the intended Person Card, add
`discord` / `studio` / Human / `111111111111111111` (invented user ID).
For cross-platform recognition, link the WebChat profile separately to
that same person. A Discord display name, mention, DM room or guild ID
never identifies a contact. Lookups do not release memories to the channel.
See [evidence and limits](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Openclaw-connector#discord-account-lookup).

## Tests

Run from the Resonance root with the Observatory test environment ready,
Node 24.22.1 and existing local packages:

```sh
OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw
OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw scripts/test-openclaw
TEST_NATIVE_CODEX=1 OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw scripts/test-openclaw
TEST_EMBEDDED=1 OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw scripts/test-openclaw
```

The second command adds a three-process retention test using OpenClaw
2026.12.14 and Lossless Claw 1.3.0 with synthetic SQLite sessions. It needs
a private temporary directory (default under /tmp). No Gateway connection
or model is required. Positive audience and request metadata are simulated.
The unified scenario checks standing, memory and mention markers on the outgoing
request and a tool follow-up, then checks the transcript, Lossless replay,
summary and restart for leaks. A deliberately visible echo is a separate control.
Add `TEST_COEXISTENCE=1` to that second command for the [combined offline
rehearsal](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/M14-coexistence), including the installed Active
Memory and memory-core indexer with deterministic local test vectors.

The third command also needs the bundled Codex 0.178.0 executable, a
loopback socket and `timeout`. It runs a separate test-only hook, a disposable
app-server and scripted Responses endpoint. It imports private relay helpers
from the pinned distribution. This is a placement test, not an activation
path. Recheck those helpers and dispatch wiring on upgrades.

The fourth command exercises `agent --local` with a clean temporary state,
private Unix socket, disposable Observatory space and a loopback-only HTTP
recorder. The test adapter is not packaged. It supplies synthetic channel and
audience facts for the positive cases and accepts only scripted inputs to
this recorder. No private Gateway data, paid API or live configuration needed.

`TEST_UNIFIED=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`
adds the private notebook reader to both the invented Discord SDK and
isolated WebChat Gateway exercises. No live credentials are needed. Unset
`TEST_LINKED` and `TEST_CARDS`: the script rejects either retired flag,
even when combined with `TEST_UNIFIED`.

`TEST_EPISODES=1` adds a separate unified WebChat rehearsal that checks the
stored final reply after a tool continuation. `TEST_MEMORY_HOST=1` runs that
scenario with memory-core, Active Memory and Lossless Claw, and checks the
saved history for injected markers. Use the first command above for the
episode flag and the second (with `LOSSLESS_ROOT`) for the memory-host flag.
Neither flag requires setting `TEST_UNIFIED` separately.

Run `TEST_AUTHORITY=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`
for the separate host-permission matrix. It creates eight disposable CLI
homes, including a no-data native memory registration in test state only.
It never calls the card service or sets audience fields. A fixed public marker
checks actual hook permission at a loopback recorder. This diagnostic is not
part of the packaged plugin.

`TEST_CHANNEL=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`
adds a registered, signed, in-process channel rehearsal. The fixture compares
pre-bound and new sessions in separate scratch homes. It uses an internal
registry loader for the pinned version, the public channel SDK, a private
Observatory socket and a loopback scripted reply recorder. An owner DM is
expected to get a private audience but **no card read**: explicit input
origin and the required request shape are absent. Guest and group turns
must remain isolated. No actual messaging account or Gateway is involved.

`TEST_SIGNED_TURN=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`
tests a **separate** single-turn authorization contract. A pinned signature,
explicit host source metadata, private audience, fixed route and non-storing
request are checked against a loopback responder. It chooses a color from a
reviewed synthetic preference. The normal reader remains unchanged and does
not infer origin from missing fields. This is not a live configuration option.

`TEST_DISCORD=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`
sends invented Discord-shaped messages through the host inbound SDK, a
loopback reply recorder and a private identity socket. No Discord connection.

`TEST_WEBCHAT=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`
starts a temporary loopback Gateway on a trusted test host. It compares two
proxy-backed profiles, shared Owner UI and CLI sends, and an isolated scheduled
turn. A scripted tool call also sends a turn between two disposable agents.
The packaged adapter uses a private identity-only reader; no memory grant is connected. Account authentication alone does not prove
human presence. See the isolation notes before running this test.

See the [connector guide](../../docs/openclaw-connector.md) for results and remaining tests.
Software: AGPL-3.0-only. Original documentation: CC BY-SA 4.0.
