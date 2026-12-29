# Observatory · Unreleased changes since 0.5.1

**Schema 18 is a breaking development change, not a published upgrade.**
The owner directory now lives in the memory notebook. The dashboard remains
an independent scoring sandbox. Only unified notebook recall is supported;
the private reader requires `OBSERVATORY_RECALL=unified`. Workers and private
sockets remain separate opt-ins, not Compose services.

Stop all readers and writers and verify a paired cold backup before first
startup. New stores omit the manual library. Upgrades freeze its history in
read-only `archive_*` tables, clear old reader grants and retain the active
notebook, identities and account links without importing archived evidence.
Rollback requires restoring both mounts together with their matching old build.
See [upgrade instructions](README.md#upgrade-to-schema-18).

## Published 0.5.1 · First Resonance pilot

Try a memory review queue with invented observations. Compare preset cases,
inspect the evidence behind a score and decide what to keep. Local llama.cpp
inference is optional. Use synthetic data only. This pilot does not connect
to OpenClaw, import conversations or train a model.

### Changes from Asterkeep 0.5.0

- The Compose service, image and Python package are now called observatory.
- New installs can set OBSERVATORY_PASSWORD without also setting the old
  ASTERKEEP_PASSWORD. Legacy Compose settings still work.
- The standalone ZIP includes a source build and a registry Compose override.

### Install the published pilot only

Use the 0.5.1 release, not this checkout. Download both attachments and run `sha256sum -c observatory-0.5.1.zip.sha256`
before extracting. Open observatory/README.md for setup and storage instructions.
For the published image, after configuration, run this from the extracted directory:

```sh
docker compose -f compose.yaml -f compose.registry.yaml up -d --no-build --pull always
```

Upgrading from Asterkeep? Stop it first, make a cold backup of both mounts
and test on copies. Keep the database filename asterkeep.db. Never point
both services at the same data.
