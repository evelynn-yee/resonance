# Observatory · offline OpenClaw prototype

Disabled by default. Do not install on a live Gateway. The synthetic mode
only accepts one invented direct conversation and a fictitious embedded
model route. No network, capture, transcript writes, tools, inference or
reflection. It does not own the memory or context engine slot.

The prompt hook checks eligibility but contributes no content. The final
request hook can add a fixed fictional card block to a copy of a matching
request. There is no fallback to early injection. This is not a working
native Codex route or a claim that a provider retains nothing.

Run from the Resonance root with the Observatory test environment ready,
Node 24.22.1 and existing local packages:

```sh
OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw
OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw scripts/test-openclaw
TEST_NATIVE_CODEX=1 OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw scripts/test-openclaw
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

See docs/openclaw-connector.md in Resonance for results and remaining tests.
Software: AGPL-3.0-only. Original documentation: CC BY-SA 4.0.
