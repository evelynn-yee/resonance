# Distillery · development checkout

What might those observations teach? Test interpretations against counterexamples and export reviewed examples.

[Resonance source](https://gitea.evelynn.dev/binary-star-labs/resonance) · [Release notes](RELEASE.md)

For the architecture and data contracts, open `docs/architecture.md` and
`contracts/README.md` at the matching commit. Standalone ZIPs omit those files.

**The 0.7.1 release was synthetic-only.** This development build still reports 0.7.1 but accepts authorized personal or invented sources. Record the exact revision.

One FastAPI container, one worker, one local SQLite library. The app cannot identify private material from its text. The preview from 0.0.1 is obsolete; no preview state is imported. No training, live Observatory connection or automatic promotion. No inference service is needed to exercise the entire scripted flow.

## First install on Unraid

1. Start in apps/distillery in a clean checkout, or the extracted standalone directory containing compose.yaml. Keep dotfiles. Make sure the preview is stopped if it uses port 8766. Do not reuse Observatory's folders. Use Docker Compose v2 or later with network access to pull Python and install pinned wheels. No GPU, privileged mode or Docker socket.
2. Copy .env.example to .env **only on a fresh install**. Set OWNER_PASSWORD to a unique random password of at least 16 printable ASCII characters (e.g. generate with openssl rand -hex 24). Protect .env; Docker administrators can read environment values. Never post the file or a rendered Compose config. Use absolute CONFIG_PATH and DATA_PATH, e.g. /mnt/cache/appdata/distillery/config and /mnt/cache/appdata/distillery/data. Replace cache with the real local pool, outside mover activity, not /mnt/user, SMB or NFS. Check IDs with id nobody if appropriate; set PUID/PGID and create both directories writable by those IDs. Example for **new** paths and UID/GID 99:100:

       install -d -m 0750 -o 99 -g 100 /mnt/cache/appdata/distillery/config /mnt/cache/appdata/distillery/data

3. In the project directory:

       docker compose config -q
       docker compose up -d --build
       docker compose ps
       curl -fsS http://127.0.0.1:8766/health/ready

4. Default binding is loopback. Forward locally from your computer: ssh -N -L 8766:127.0.0.1:8766 USER@HOST. Open http://127.0.0.1:8766 and sign in as **owner** with your password. Use TLS or a tunnel for remote access; Basic auth by itself is not encryption. Do not expose this port publicly. Only liveness and readiness are anonymous. If mounted paths fail, inspect permissions and logs; never switch to privileged mode. Run one instance per database.

All originals, profile revisions, job history, settings and approvals are in /data/distillery.db and its SQLite journal. /config is reserved and checked for writability; no generated configuration files are expected there yet. A blank library after a restart usually means the wrong mount. Stop and verify paths before creating new records.

## Five-minute offline walkthrough

- **Overview:** load Night Shift. Expect four new passages. Process new material → review the four request bodies → confirm. Default provider is an offline script, not a model and not a quality reference.
- **Interpretations:** inspect the first passage and the direct repair request. Select those two for synthesis, preview and confirm. Refresh when a run finishes if the page has unsaved edits. Compare the new conditional claim with its exception. Approve a reading. This is not example approval.
- **Workshop:** draft an example, edit it, approve it. The demo generator deliberately returns one canned example; give each example a distinct prompt before exporting multiple rows. Critique uses the saved version. Changing or unapproving a reading makes dependent drafts stale. Generate a fresh one.
- **Datasets:** preview the two-message row, select it and download. Open train.jsonl locally. The ZIP always includes eval.jsonl (possibly empty) and lineage.local.json. Keep lineage private. The register tracks invalidated bundles, not their original byte archives. Removal cannot retract outside copies.
- **Curator:** give the offline profile a new name, save it, run the bench test, and explicitly pin it for read. Process new material again: expect zero requests and four skipped. Reinterpret only one selected item via Sources. Use the run selector and comparison section to inspect both versions. Pins affect future jobs only. Re-pin the former revision to roll back. Saved outcomes include no-finding results. Failed jobs stay excluded from automatic retries; reconcile before retrying.
- **Test bench:** compare two validated revisions on seven synthetic checks. The score only measures claim versus abstention, not accuracy. Manually inspect content, citation relevance, identity attribution and counterexamples. Scripted success is not calibration of Astra.
- **Operations:** review saved job IDs, latency, usage, reservations, failures and state. Pause stops new work, not a request already dispatched. Interruptions mark running calls failed, pause the queue and retain previously approved queued tasks. No automatic retries. Check the provider before retrying; the original may have been billed. A retry is a new explicit request.

## Preparing sources for export

For a Forge training run, assign **different works** to `train` and `eval` at import, use the same target voice and permit export for each source. Keep related variants in the same split. Night Shift alone gives you a training-only ZIP: Forge can import it but cannot train on it without held-out examples.

Select 1–500 approved examples, including at least one training row. Prompts must be unique after case folding and whitespace normalization. Both the ZIP and its uncompressed contents, including lineage, must fit within 16 MiB. Review the rows yourself; passing these checks does not establish independence or permission to share.

## Input formats

Choose **Personal source** for your own material. This sets `synthetic:false`;
cloud and export permissions are separate and default off. If any source in a
reviewed export is personal, the whole ZIP is labelled non-synthetic. Use the
development Forge importer for these bundles. Do not relabel old exports.

Each source has one target voice, format, split and work ID. Set the same work ID for related derivative material before generating examples. Source names and IDs are not prompts. Use UTF-8 without BOM. A directly loaded, unedited file preserves original bytes; typing/editing submits the browser text. Keep under 500,000 bytes, 250 target passages and 32,000 bytes per passage. Failures block the import instead of clipping. Preview shows counts and the first three new passages. Imports are atomic, not inference jobs.

- RP: Speaker: text on each line, blank line between scenes. Target name match is exact. Other speakers provide context. Separate OOC and ambiguous narration before import.
- Fiction/observation: blank-line paragraphs. Manually select the relevant voice and remove unrelated material. A fictional trait does not establish a personal memory.
- JSONL: one {"speaker":"Mira","text":"Hello."} object per line. Only the selected speaker is considered.
- Discord: {"messages":[{"id":"1","author":{"name":"Mira"},"content":"Hello"}]}. Optional reference.messageId must identify an earlier message. Only explicit direct reply context is included. No bot, network fetches or attachments. Disambiguate duplicate display names before import.
- Observatory: Sources → contract test uses invented change pages only. Local-only with export blocked. It does not authenticate to Observatory or read its live records. No owner credentials should be supplied.

Passages are deduplicated by voice and whitespace-normalized content. Group related variants manually: deduplication does not prove independence. New file versions are separate sources; withdraw obsolete evidence first. Withdrawal removes the active payload and invalidates descendants, not secure erasure of WAL, backups or downloaded files. Grant flags govern the whole source including derivatives. Do not use this lab as a private archive.

## Local and remote providers (optional)

Deployment credentials go in .env, **not** prompts or source text. Restart via docker compose up -d after editing the environment. Changing provider, opening history and exporting reviewed results never automatically submits a model request. Validate each saved profile using Test bench before pinning stages. Bench validation checks response shape on a single read, not every stage or judgment.

**llama.cpp:** set LLAMA_ORIGIN to a trusted server origin only, e.g. http://llama-server:8080 (no /v1). Optionally set LLAMA_KEY. Set SHARED_NETWORK to an existing user-defined bridge and use the following form for every Compose command if using Docker service names:

    docker compose -f compose.yaml -f compose.network.yaml config -q
    docker compose -f compose.yaml -f compose.network.yaml up -d --build

Localhost inside the container is not the host. Use Find models or an exact identifier. JSON Schema is default. Optional local GBNF must produce the canonical output shape shown in Curator. Empty grammar restores schema mode. No unconstrained fallback. If a server reports a model alias different from the selected ID, inspect it before proceeding.

**OpenAI:** off by default. A separate project API key, GPT-6.3 Astra access and explicit spend approval are required. ChatGPT/OpenClaw credentials are not imported. Only after authorization set ENABLE_OPENAI=yes, OPENAI_API_KEY, INPUT_USD_M and OUTPUT_USD_M (positive USD per million tokens, use conservative applicable pricing), and MAX_USD (cumulative deployment reservation limit). Check actual project pricing and provider-side controls first. Rates are operator supplied; a reservation is not a guaranteed billing cap. Reservations use a byte-based input allowance plus the output reserve, accumulate even after failure or cancellation, and do not reset on restart. No silent provider substitution. Re-enable only with pending jobs understood.

Select OpenAI in Curator, save, preview the synthetic bench request, and confirm only if intended. Pin read and synthesis if desired. Each new source must explicitly allow cloud use. The built-in sample is local only. A mix containing local-only data blocks the run; use Sources for individual passages instead. Review every request, including instructions, in the confirmation dialog. A direct Responses API request sets store=false, not zero retention. Check https://developers.openai.com/api/docs/guides/your-data . No automatic de-identification; use only data authorized for that endpoint. Avoid entering secrets in any UI field.

## Backup, upgrade and recovery

Pause, let in-flight work finish, stop via docker compose stop. Back up both entire directories including journal files, plus .env, matching source and image version securely. Never copy only a live SQLite file. Restore into **empty** paths with matching ownership and matching image/config, using a separate Compose project and port for a rehearsal. With no worker running:

    docker compose run --rm --no-deps distillery python -m distillery.verify

Then start, check health, profiles, sample history, review states and skips. Keep the original untouched. This is the first persistent schema; newer unknown versions are rejected. For rollback restore matching mounts and code together. Review queued settings before reconnecting providers.

## Test and pilot checklist

From the repository root, run `scripts/bootstrap distillery` and `scripts/test distillery`. For a standalone ZIP, use an isolated Python 3.13 environment in the extracted app directory, install `requirements.txt` and run `python -m unittest discover -s tests -v`. Optional browser tests require Node, playwright-core and Chromium on the test host (not the image): sh tests/browser.sh. They use a disposable loopback server on port 18766. Do not run with that port already occupied.

Before moving beyond the lab: verify Docker build, both mounts, protected access, restart and recreation, shared bridge, host cold restore, and optional live providers with invented input. Record actual server IDs, semantic errors, blind calibration results and any missing counterexamples independently from schema success. Review source permissions, withdrawal, redaction and cost controls before proposing a private pilot. Training, automatic promotion and edits to Observatory are outside this build.

[Licensing](LICENSING.md) · Software: AGPL-3.0-only · Documentation: CC BY-SA 4.0
