# Observatory · offline OpenClaw prototype

Disabled by default. Do not install on a live Gateway. The `synthetic` mode
only accepts one invented direct conversation and a fictitious embedded
model route. Only a private Unix socket; no capture, transcript writes, tools, inference or
reflection. It does not own the memory or context engine slot.

The prompt hook checks eligibility but contributes no content. The final
request hook can add a reviewed synthetic preference to a copy of a matching
request. All modes require `OBSERVATORY_REHEARSAL_SOCKET` and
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
Only `main` and canonical dashboard UUID session addresses are supported.
A successful lookup reports `linked` or `unlinked` at debug level, not IDs.
No changes to model requests, no identity creation or fallback to name matching.
Missing or inconsistent evidence, cron and unsupported sources are skipped.
This mode is separate from `synthetic-active`; no live memory release.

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

`TEST_WEBCHAT=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`
starts a temporary loopback Gateway on a trusted test host. It compares two
proxy-backed profiles, shared Owner UI and CLI sends, and an isolated scheduled
turn. A scripted tool call also sends a turn between two disposable agents.
The packaged adapter uses a private identity-only reader; no memory grant is connected. Account authentication alone does not prove
human presence. See the isolation notes before running this test.

See docs/openclaw-connector.md in Resonance for results and remaining tests.
Software: AGPL-3.0-only. Original documentation: CC BY-SA 4.0.
