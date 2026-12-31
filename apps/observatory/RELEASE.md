# Observatory · Unreleased changes since 0.5.1

**Breaking development baseline, schema 22.** Use new empty paths or a verified
[offline schema 20 or 21 copy](../../docs/notebook-maintenance.md), never an in-place upgrade. Preserve old mounts with the old build. No release or tag change.

One original interpretation per receipt. Contextual scores and field-by-field
reflection replace persistent synthesis. The unified reader can fill unknowns in direct cards with explicitly marked
owner foundations. These are not memories. Compaction uses reversible membership,
not generated summaries. Update connector and reader together. FTS5 required.
See [setup instructions](README.md#schema-22--new-mounts).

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
