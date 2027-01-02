# Observatory · Unreleased changes since 0.5.1

**Breaking development baseline, schema 22.** Use new empty paths or a verified
offline schema 20 or 21 copy, never an in-place upgrade. See
`docs/notebook-maintenance.md` at the matching commit. Preserve old mounts
with the old build. No release or tag change.

- The ordinary web build includes the scoring dashboard and `/notebook`.
  It does not launch connector sockets or a learning worker. The separate
  private pilot (`docs/pilot-deployment.md` in the checkout) can supervise these roles in
  one container. Update the connector and reader together; use `unified`.
- Link exact accounts per observer. Human capture and optional episodes
  (including the final assistant reply) need separate, explicit authorization.
  Neither permission is implied by recall. FTS5 is required.
- Hybrid dreams use current interpretations to revise contextual scores and
  publish cited cards with an owner journal. Starting values and direct card
  edits are not new evidence. Compaction is reversible, not deletion.
- Model setup prepares commands only. Processing, scheduled reuse, semantic
  theme matching and live query embeddings are separate choices. Review
  destinations and costs before enabling them. A scorer change can trigger
  reassessment; a changed embedding space requires reindexing.

See [setup instructions](README.md#schema-22--new-mounts). A development ZIP
with `BETA.txt` uses its own commit-tagged web image, **not** the release below.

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
