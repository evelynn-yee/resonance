# Distillery 0.7.1 · First Resonance pilot

Review synthetic examples, compare interpretations and export approved work. No live Observatory sync. Use synthetic data only.

Download both attachments and run `sha256sum -c distillery-0.7.1.zip.sha256` before extracting.
Follow the included README.md to configure `.env` and prepare storage. For the
published image, **replace** the source build command with this command in the
extracted distillery directory:

```sh
docker compose -f compose.yaml -f compose.registry.yaml up -d --no-build --pull always
```

PLAN.md is the design, not a claim that every item shipped. README.md describes the actual controls.

Implemented: single-process authenticated service, durable SQLite library, manual format-specific imports, original bytes, duplicate checks, manual splits, versioned curator profiles with independent pins, bench, structured response adapters, explicit request previews, queued jobs, reviews, evidence, saved comparisons, synthesis, draft/critique, JSONL/lineage export, local fixture feed and invalidation. The default script is intentionally simple.

Changes from the plan:
- Real Observatory sync depends on a scoped upstream API; only the transactional synthetic fixture contract runs. No plugin or owner credential. No private-mode switch.
- One workspace, immutable profile records in SQLite, no separate profile files. Canonical stage schemas, shared editable instruction plus fixed stage tasks; no arbitrary field mapping, aliases, per-stage prompt designer or editable drafts before Save. Use different pinned profiles. No automatic splitting, attempt retries or bulk retry.
- Manual input preparation and identity checks; no automatic redaction, character inference or exact-passage training. No claim of secure erasure. Cloud grants are on entire synthetic sources, not a private policy engine.
- Dashboard compares saved results on the same input IDs. No semantic cross-run alignment, automated merge/split or weighted trait scores. One finding per passage or synthesis. Most recent complete results and explicit run history; human review required. Test bench scores existence of a finding, not its meaning.
- Full-state UI for small test collections, not a high-volume archive. Use small batches. No pagination, background synchronization, tokenizer, token-balanced sampling, trainer or adapter verification. Exports check work split, approvals, simple secret patterns and near duplicates; leakage checks remain partly manual.
- Restore verification checks database integrity and stored originals. Actual Docker/Unraid and live provider validation are separate from unit and browser tests.

The synthetic tests use mocked OpenAI and llama.cpp HTTP responses, offline fixtures and temporary databases. No account credentials, project data or real examples ship with this archive.
