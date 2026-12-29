# Observatory · offline OpenClaw prototype

Disabled by default. Do not install on a live Gateway. The only other mode,
`synthetic`, accepts one invented direct conversation and one fictitious model
route. No network, transcripts, configuration of real identities, tools, model
requests, collection or reflection. It does not own the memory slot.

Run `OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw` at the Resonance
repository root with the Observatory test environment set up. Use an existing
OpenClaw 2026.12.14 package and Node 24.22.1. This stages the files and SDK peer
in a temporary directory. No plugin install or Gateway connection is needed.

The SDK builds the prompt and checks the returned user input range. Positive
tests simulate the audience grant, direct-channel metadata and compression
summary. A separate negative test omits audience authority. The packaged
fixture is static; the bridge test replaces it with a sequence of reviewed
fictional card snapshots from a temporary Observatory database.

The plugin cannot erase an earlier copy in conversation history. See
`docs/openclaw-connector.md` in Resonance for limits and remaining tests.
Software: AGPL-3.0-only. Original documentation: CC BY-SA 4.0.
