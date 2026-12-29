# Observatory · development OpenClaw connector

Disabled by default. In an isolated local installation, link the OpenClaw agent
and partner accounts once in the space editor. Use the same instance name for
Discord and WebChat. The private reader shares the existing Observatory mounts;
it does not start a queue, initialize a database or call a provider. Use a socket
in a directory accessible only to the two trusted processes.

1. Set `OBSERVATORY_CONFIG`, `OBSERVATORY_DATA`, `OBSERVATORY_INSTANCE` on the
   reader and share `OBSERVATORY_LINK_SOCKET` (absolute path) and a fresh
   `OBSERVATORY_LINK_TOKEN` (32 random bytes in lowercase hex) with the adapter.
   Never reuse the owner password. From `apps/observatory`, with its environment:
   `python -m uvicorn observatory.linked:factory --factory --uds "$OBSERVATORY_LINK_SOCKET" --no-access-log`.
2. Use plugin config `{"mode":"linked","instance":"studio","discord":"direct-and-guild"}`
   with the matching instance. Omit `discord` for WebChat and peer agents only;
   `direct` accepts DMs without guilds. This is one trusted local instance, not
   an isolation boundary for multiple owners. Stop the reader or rotate the
   token to disable installation access. Unlink specific accounts in the UI.
3. The current text cue goes to the socket. Selected facts enter the configured
   model request and may influence visible answers. Check the destination and
   participants. The adapter never saves a transcript or modifies stored messages;
   the host, provider and model output can still retain information. Text-only
   embedded requests are supported, not CLI or native app-server dispatch.
   Run `TEST_LINKED=1 OPENCLAW_ROOT=... scripts/test-openclaw` from the repository
   root for an offline exercise. No live server or credentials required for tests.

Optional [local semantic expansion](../../docs/openclaw-connector.md#local-semantic-expansion)
is a **reader** setting. It does not require a new OpenClaw permission. The
observation experiment is a bounded client test, not an installed listener.

## Original offline controls

Disabled by default. Do not install on a live Gateway. The `synthetic` mode
only accepts one invented direct conversation and a fictitious embedded
model route. Only a private Unix socket; no capture, transcript writes, tools, inference or
reflection. It does not own the memory or context engine slot.

The prompt hook checks eligibility but contributes no content. The final
request hook can add a reviewed synthetic preference to a copy of a matching
request. The three synthetic modes require `OBSERVATORY_REHEARSAL_SOCKET` and
`OBSERVATORY_REHEARSAL_TOKEN` in the disposable process. No default reader. There is no fallback to early injection. This is not a working
native Codex route or a claim that a provider retains nothing.

`synthetic-active` is a separate read-only experiment for fictional Rook,
Owl and Kit. It matches the direct partner first, then up to two other people
named in the current message or previous exchange. Each observer gets only
its own view. See [selection rules and limitations](../../docs/openclaw-connector.md#active-recall-offline)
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

Discord is **off by default**. In `synthetic-identity` only, set `discord` to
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
See [evidence and limits](../../docs/openclaw-connector.md#discord-account-lookup).

### Tests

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

See docs/openclaw-connector.md in Resonance for results and remaining tests.
Software: AGPL-3.0-only. Original documentation: CC BY-SA 4.0.

Optional [reviewed workspace profile](../../docs/openclaw-connector.md#reviewed-workspace-profile-optional):
`reviewedProfile` in linked mode projects only explicitly approved, still-present
one-line directives before bootstrap injection for one agent. Off by default.
This changes the prompt for **all bootstrap runs** of that agent, independently
of account linkage. It does not edit files or approve memories.
