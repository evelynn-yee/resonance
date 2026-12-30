# Memory-first Observatory · isolated development workflow

**Unreleased schema 18, not published 0.5.1.** The notebook is the only
active memory workflow. The dashboard scoring sandbox remains independent;
its jobs never become notebook evidence. Use separate demonstration and
personal installations. Do not share production mounts, sockets or profiles.

## Cutover and rollback

1. Stop **all readers and writers**: disable the plugin and any restart jobs,
   stop private sockets, workers and the owner app. Record the exact old build.
   Take and verify a [paired cold backup](../apps/observatory/README.md#cold-backup-and-restore)
   of **both** config and data, including all spaces, with the old build.
2. Rehearse on isolated copies. Start only the new owner app to migrate the
   root and registered spaces. New databases omit manual tables. Upgrades
   preserve historical material in read-only `archive_*` tables and clear
   retired reader grants. No archive import, replay or inference occurs as
   part of migration. Existing active notebook records, controls, dream clock,
   identities and account links survive. Treat archives as sensitive.
3. Stop the owner app and verify the migrated pair with the new build. Check
   each observer, permissions, queues and destinations before enabling the
   matching worker, reader, plugin or writer. Older plugin modes fail closed;
   there is no automatic changeover or fallback to archived fields.
4. To roll back, stop everything and restore **both** original mounts together
   to fresh paths, with the matching **old build** and environment only.
   Never run old code on upgraded stores. Recheck restored permissions before use.

## Deployment boundary

Use a private, owner-controlled host. Compose starts the web service only.
In `/notebook`, choose **+ New space**, then **Contacts & linked accounts**.
Create contacts and link the agent and speaker accounts exactly. Record the
space ID as `SPACE`. A label or alias cannot select a speaker. An account
match does not prove human presence. Each observer has a separate database,
but the owner can access all of them; these are not separate OS tenants.

Run trusted operator processes from `apps/observatory` with the matching Python
environment. Set `OBSERVATORY_CONFIG` and `OBSERVATORY_DATA` to the absolute
paths of the same two **root** mounts, not a child space. Use the same stable
`OBSERVATORY_INSTANCE` on the reader and writer and `instance` in the plugin.
Use private socket directories with `umask 077`. Never expose these sockets
on TCP. Use different credentials for owner, intake, reader and writer.

### Inference worker

Authorize every destination before submitting reports. For `run`, `drain`,
`dream` and `reindex`, set `OBSERVATORY_EMBED_URL`, `OBSERVATORY_EMBED_MODEL`
and a stable `OBSERVATORY_EMBED_REVISION`. Use the same values on a reader
with semantic search enabled. For a protected local endpoint set the exact
`LLAMA_KEY_ORIGIN` and inject `LLAMA_KEY` privately. Verify the origin before
sending evidence. `reindex` needs only the embedding settings and store access.

For processing, set `LLAMA_ORIGIN` to the local joint scorer's origin. `PROFILE`
is the path to a private JSON `llama.Profile` with matching `url`, `model`
and an explicit `prompt` for [the joint schema](../apps/observatory/observatory/memory_inference.py).
The worker supplies the output schema. The scorer gets `memory` and
`interpretation` and returns seven ratings, three flags, `why` and `fit`
(`supported`, `unclear` or `contradicted`). Keep private prompts outside the
checkout. Choose `ROLE` explicitly:

- `llama/model-name` uses the local origin.
- `openai/model-name` with `--gateway` uses a separately authorized OpenClaw
  Gateway, checking the exact provider and model without fallback.
- `openai/model-name` without `--gateway` uses the direct API. Only if authorized,
  set `ENABLE_OPENAI=yes` and supply `OPENAI_API_KEY` in the **worker**
  environment, not the web Compose file or command arguments. Provider calls
  may incur costs and providers may retain data.

Example for an approved local role:

```sh
python -m observatory.memory_worker "$SPACE" run --profile "$PROFILE" \
  --interpreter "$ROLE" --dream-seconds 86400
```

Run one worker per space. Stop it before one-shot `drain` or `dream` (same
model arguments) or `reindex` (embedding settings only). Omitting
`--dream-seconds` disables periodic consolidation. The first eligible check
can run immediately; after success the clock survives restart. Intervals are
elapsed seconds, not fixed wall-clock times. A busy queue defers the run.

Use `python -m observatory.memory_worker "$SPACE"` with one of these actions:

- `inspect` displays sensitive local evidence, decisions, revisions and
  citations. Do not pipe it to shared logs.
- `retry --event ID` retries operational errors after addressing their cause,
  not rejected or ambiguous interpretations. For a substantive correction
  submit fresh evidence with a new ID and `replaces`.
- `withdraw --event ID` retires that source and descendants immediately. This
  is logical removal, not secure erasure of history, backups or replies.

Stop the writer, reader and worker to disable the experiment. Revoking a link
blocks future access through that pair; it is not a deletion request.

### Optional connector

1. **Read first.** Follow [plugin setup](../plugins/openclaw-observatory/README.md).
   Set `OBSERVATORY_RECALL=unified` explicitly on the reader and configure the
   plugin with `{"mode":"unified","instance":"studio"}` for a `studio` instance.
   Review channel and model audiences, including other people's cards. Keep
   guilds off for private data. The current cue can go to the configured
   embedder. Without it, the reader still uses current cards and word matches.
2. **Capture separately.** Only where **every** eligible message is cleared
   for all processors, set a different absolute `OBSERVATORY_CAPTURE_SOCKET`
   and a separate `OBSERVATORY_CAPTURE_TOKEN` (32 random bytes as 64 lowercase
   hex digits) on writer and plugin. On the writer set `OBSERVATORY_CAPTURE_SPACES`
   to comma-separated space IDs and `OBSERVATORY_CAPTURE_SCOPE=synthetic` for
   this rehearsal. Start the writer:

   ```sh
   python -m uvicorn observatory.learning:factory --factory --uds "$OBSERVATORY_CAPTURE_SOCKET" --no-access-log
   ```

3. Enable `"capture":true` in the unified plugin configuration. Finally allow
   capture for the selected observer on `/notebook`. It starts off for a new
   space. A validated human turn needs a successful bound read, even when no
   context was returned. Changes to either link or the control generation
   invalidate the write. No bot, assistant, tool or peer result is a report.
   This is not consent detection. A timeout, full queue or stopped writer can
   lose a turn. Repeating the same accepted event is idempotent; a fresh WebChat
   run without a native message ID can look new. No permission for personal
   traffic is implied.

## Owner notebook and recovery

`/notebook` is the owner-only screen for the selected observer. No inference runs inside the web request. Capture permission is independent of the external writer configuration. Pause disables capture and new reports, cancels an outstanding dream request and pauses processing, not unified reads. Disable recall separately to stop both new unified context and capture. Neither action recalls a provider request or reply already sent. Resume and allow recall leave capture off. Stop the processes for a full shutdown.

An explicit dream request is serviced by `run` when idle even without a periodic interval; it is not a scheduler change. Success (including zero revisions) advances the clock. Failed attempts log an error class and do not advance it. Inspect pending/review rows before assuming background work has finished. A retry requires an exhausted operational error; a substantive hold cannot be approved into evidence. Close a pattern review to remove it from the queue without changing its non-current status. Correct or withdraw the source to resolve a held interpretation. A correction is atomic: rejected intake leaves the original unchanged. A correction screened as incidental is held for review, not silently discarded. Withdrawal logically retires descendants, not every historical copy.

After an offline restore **keep all connectors and workers stopped**. Review restored account links and permissions, including previously revoked ones, queued requests and raw reports. Verify the stopped stores with the matching release, check the embedding model/revision against the configured one, and explicitly reindex if needed. The offline verifier checks internal index consistency, not which service will start. Recheck links, cue routing, read/write isolation, and a synthetic correction before reconnecting. Never infer consent from an old backup.

## Trusted manual example

With a disposable `finch` contact already defined, pass one JSON object on stdin to `python -m observatory.memory_worker "$SPACE" submit`:

```json
{"event":"demo-1","subject":"finch","scope":"synthetic","origin":"user","authorized":true,"text":"I fold an example out of scrap paper before I try expensive paper."}
```

A second example `demo-2` might describe testing a design with spare fabric. A possible interpretation is “They try cheap paper first.” A possible understanding is “They may prototype with inexpensive material before committing.” `demo-3` with `"replaces":"demo-1"` retires the original and dependent pattern before replacement scoring. `origin:self` requires `perspective:self` with the observer's own subject ID, or `perspective:relationship` with the partner's ID. The source must be an original observer report, not a generated answer or retrieved quote. No direction is inferred from wording. All notebook events in one space must use the same scope. Intake and interpretation share the same text check: printable characters, newline, tab and carriage return only. In particular, zero-width joiners and nonbreaking spaces are refused before replacing evidence, not stripped from a quotation. A withdrawal requeues eligible surviving readings of the invalidated pattern, since similarity to one reading does not imply similarity to all the others. Exact current and held groups are reused. Pause, withdrawal and dream cancellation are checked between inference stages, not a guarantee that an in-flight call can be stopped.

## Storage and processing

- `experiences` is a bounded pending queue plus receipts, primary text and outcomes. Skips clear the raw text, while reviews are quarantined. Only scored current readings enter `memories`; non-current proposals can be retained for inspection. Independent `synthesis_jobs` survive restarts. Calls happen outside write transactions. Repeated operational failures move to review. These are not dashboard jobs.
- Search every current interpretation in the same space, subject and perspective at cosine similarity ≥ `--similarity` (default 0.56). No top-k truncation in synthesis. Require more than one distinct reading. Large inputs are batched with a provisional synthesis; independent checks must pass for every batch. No stored understandings or cards are used to interpret new evidence. Replace narrower patterns whose entire support was checked again. Salience and source fit are separate; a held proposal is not evidence. No guarantee of semantic independence or correctness.
- `supports` is a directed record of immutable revisions. `memory_vectors` holds normalized, model/revision-bound float32 indexes of current interpretations, understandings and dreamed cards. A changed embedding model requires `reindex`. No embedding of archived, raw or quarantined records by this index. Withdrawing evidence retires affected cards conservatively, including decision context that was not quoted. Withdraw or replace the actual source; eligible surviving evidence is queued for new synthesis, not promoted directly.
- Dreaming runs per perspective, selecting screened text with citations for [`fields.FIELDS`](../apps/observatory/observatory/fields.py). Unknown = JSON null. Conflicting batch proposals abstain. Unknowns and history-only fields stay out of the reply. An unchanged input list skips generation; changes during model calls cancel the transaction. A stored card is never a new observation. First-person input is required for Soul and Relationship learning. No model-training, Distillery transfer or writes to workspace directives.
- Unified reader: direct cards plus optional directional recall. At most one embedding request, up to four memories (cosine ≥ .56) and two other subjects from unambiguous names or aliases. Only when no known name was matched (ambiguous names count as matches), an English “who/whose/which person” cue can select one clear card match (≥ .62 and ≥ .055 ahead of every other person). These are conservative pilot settings, not calibrated probabilities. See the [wire contract](../contracts/README.md#unified-observatory-development). Model output may echo context even when request-only injection is working.

## Verification

Run `scripts/test observatory` and `TEST_UNIFIED=1 OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw scripts/test-openclaw`. Tests use local invented data and dummy providers. The SDK exercise verifies WebChat end-hook capture, Discord SDK read routing and an actual tool continuation. It does not establish native app-server support, real Discord capture or provider deletion. Do not use a production profile to run these checks.
