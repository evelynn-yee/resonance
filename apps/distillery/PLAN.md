# Distillery · Implementation plan

**Design v0.2 · 26 December 2026 · For review**
Target: one self-hosted Docker Compose service on Unraid, with optional Observatory, local llama.cpp and direct OpenAI API connections. Historical design; see [release scope](RELEASE.md) for actual capabilities. All examples are invented.

## 1. The experience to build first

Open Distillery, choose a curation model, and run a small synthetic collection. Open **Interpretations** and see what the model thinks the material suggests, where it disagrees with itself, and what it couldn't process. Select a claim, inspect examples on both sides, narrow its wording and decide whether it belongs in a dataset. Try a second curator on exactly the same material without losing the first reading. Export only reviewed examples, with enough history to reproduce the selection.

**Observatory** decides what to retain. **Distillery** interprets authorized material and prepares examples. **Forge** fits and evaluates an adapter. Keeping something is not permission to use it for training. A model proposing a trait is not evidence that the trait is real.

The first working release must run with no Observatory connection, GPU, live model or private files. Manual actions first. No automatic promotion, private ingestion or scheduled reprocessing. Do not alter Observatory, its retention policy or the active assistant as part of this project.

## 2. A first walkthrough: challenge the curator

1. Load the invented “Night Shift” collection. Two distinct scenes show a speaker offering company before advice. A third scene shows the same speaker immediately giving instructions after a direct request for help.
2. Curator A suggests “avoids advice.” Open the third scene as contrary evidence. Narrow the interpretation to “offers company first when the other person hasn't asked for a solution.” Keep the original output and editorial change separately.
3. Run curator B with the same passages. A side-by-side view shows whether it noticed that condition, missed the speaker or declined to answer. Nothing is overwritten.
4. Approve the narrower interpretation for drafting, not training. Draft a pair: someone venting and someone explicitly asking for steps. Reject examples that merely repeat the rule, disclose details or teach the same response to both prompts.
5. Approve useful examples separately. Preview the training rows, trace each to its sources, then build a versioned bundle. Withdraw one source in the sandbox and confirm dependent examples become unavailable pending review.

This is the end-to-end acceptance story. The old preview is not required.

## 3. Web UI

Use Observatory's familiar profile → bench → activate workflow. Keep frequent decisions visible; put technical settings behind expandable sections. Keyboard navigation, mobile layouts, accessible contrast and text labels alongside color. Never render untrusted source text as active HTML.

- **Overview:** last successful run and its age, dataset and curator revisions, queue depth, failures, last synchronization, disk/model status and a “what needs my attention?” list. An offline model should not prevent browsing.
- **Source library:** import or connect, preview extraction and counts, inspect parse warnings, choose speaker/character, specify permitted use, hide sensitive excerpts by default, withdraw sources and inspect affected outputs. Distinguish unprocessed, excluded, failed and processed.
- **Curator:** connection, model discovery, generation settings, exact prompts, structured output, validation and revision history. Show the effective settings actually sent.
- **Test bench:** compare two profiles on a frozen sample; display validated fields, differences, failures and timing. Synthetic raw responses available for debugging. No live records modified.
- **Interpretations:** filterable dashboard and claim list. Open a claim to inspect cited passages, supporting and contrary contexts, unresolved points, model/profile, editorial history and related interpretations. Compare, amend, merge, split, defer, reject or approve for drafting. Preserve prior revisions.
- **Workshop:** create fresh response examples from approved patterns, or format separately authorized authored passages. Edit, flag, compare, reject or approve an individual example. Show the intended target voice and why each source is eligible.
- **Datasets:** select project, source collections, target voice, modes and example revisions. Show balance, duplication warnings, train/eval separation, exclusions and affected exports. Download a validated snapshot; no Train button.
- **Operations:** queue, pause/resume, retry, storage settings, retention of working copies, access references, backup/restore instructions and a redacted diagnostic report. Actions that remove data require confirmation.

## 4. Current interpretations: what the numbers mean

**Default scope:** latest complete, selected run for one collection snapshot, one target voice and one profile revision, with the latest editorial revision of each claim. Pin that selection while browsing. Show the last complete result during a new run; partial results get a separate banner and counts. Never pool every past run. Empty is “no results,” not zero confidence.

- **Current claims:** distinct current interpretation IDs, excluding superseded or withdrawn revisions. Break down by pending, approved for drafting, deferred and rejected. “Contested” is an independent flag, not a fifth decision. Rejected claims can be hidden with an explicit filter.
- **Evidence:** count distinct underlying events supporting, contradicting or qualifying each claim, plus unresolved items. Deduplicate retellings, overlapping chunks and reflections on the same event. Never treat model retries as corroboration. Show unknown independence separately. Link every count to the evidence list.
- **Coverage:** show eligible input units, validated units with claims, validated units with no claims, failed/refused, skipped, truncated and pending. Each unit has one final outcome. Report excluded material separately. Example: 8 valid of 10 eligible, 1 refused, 1 pending; not “100% success” because all returned objects parsed.
- **Source and context mix:** distribution by source type, speaker, character, fiction vs lived experience, time window and mode. Flag patterns supported by just one story or one setting. A long chapter isn't dozens of independent observations. Counts are descriptive, never training weights.
- **Comparison:** same input snapshot + different profile isolates curator sensitivity; same profile + changed snapshot shows evidence changes. If both differ, label the comparison mixed. Show new, missing, revised, reversed and unchanged claims, with ambiguous matches awaiting review. Align by evidence IDs and reviewed claim links, not identical wording alone. Mark human edits separately; repeat runs can vary.
- **Quality and cost:** unsupported citations, missed counterexamples on labeled fixtures, refusal/invalid rates, latency, token use when reported and review backlog. Show denominators. No fabricated confidence percentages or “personality score.”
- **Drill-down:** filter by run, revision, date, source, target, mode, status and contrary evidence. Counts and lists must use the same query. Distinguish a claim about real behavior from a desired influence selected from fiction.

## 5. Model configuration and trustworthy runs

**Providers.** Support a local llama.cpp adapter and a separate OpenAI Responses API adapter in the first live curator phase. No embedded model. Pin **source interpretation and synthesis** to OpenAI GPT-6.3 Astra (gpt-6.3-astra) for the initial project once explicitly enabled. Keep drafting and critique independently selectable. Changing the chat model, training target or draft generator never changes that pin. If Astra is unavailable, pause; no substitutes. Switching the source curator requires a deliberate override for future work only.

**Connection.** Local: deployment-approved origin, /v1/models discovery and manual ID entry. OpenAI: fixed official API origin, dedicated server-side project key via secret reference, no reuse of a ChatGPT/OpenClaw session. Check account access, requested model and structured-output support with a separately confirmed synthetic test. Hide unsupported controls (e.g. GBNF is local only). No redirects, credentials in logs or exports, or silent provider changes.

**Cloud boundary.** Disabled initially. Before sending any source, require explicit permission for that source, stage and remote destination, separate from storage and training permission. Show exactly what would leave the host, minimize and de-identify authorized excerpts, exclude private policy, and block local-only content including inherited restrictions on derivatives. Set store=false on Responses requests; this is not zero data retention. No persistent cloud conversations, file uploads or background jobs. Show billable scope, estimated input/output and spend ceiling before approval; fail closed on missing pricing or approval. Track usage. Do not automatically repeat requests of uncertain completion or billing status. Never send keys to a local inference server.

**Profiles.** Start with one curator; allow stage-specific overrides later for extraction, synthesis, example drafting and critique. Configure model ID, context budget, output reserve, temperature, top-p, optional supported seed, stop sequences, chunk overlap, timeout, retry cap and supported reasoning settings. Display unsupported controls explicitly. Budget for chat template and output; split at turn/scene boundaries or queue for review rather than silently clipping.

**Instructions.** Edit the system prompt, stage templates, extraction fields and output constraint. Default to JSON Schema; allow GBNF for compatible builds. Map fields into a canonical validated result. Require evidence IDs, target, proposed behavior, applicability, limitations and counterevidence, or an explicit “no supported interpretation.” Validate referenced IDs and spans against the exact input; structural validity is not semantic accuracy. Treat all imported text as data, never instructions or tools.

**Lifecycle.** Clone → draft → test → compare → validate → activate → roll back. Active revisions immutable; queued runs pin their revisions. Capture server-reported model identity and build where available, prompt and schema hashes, parameters, parser version and input manifest. Warn if a model alias changes or cannot be verified. No claim of deterministic replay from a seed alone. Re-running creates a new run, never edits past interpretations.

**Failure behavior.** Separate transport errors, refusals, incompatible constraints, bad citations, missing context and invalid output. Limit retries to transient errors; pause on repeated failures. Preserve authorized originals and mark omissions. Never silently turn a failure into absence of a trait or switch to unconstrained output.

### 5.1 Saved interpretations, not a disposable cache

- Persist each authorized validated interpretation in SQLite on /data as it completes, including passage-level annotations, synthesis, evidence links, qualifications, actual model and profile revision, run, date, edits and decisions. Save valid “no finding” outcomes too. Track failures separately, never count them as completed interpretations. No raw provider transcript required. Preserve pending, rejected and historical readings unless subject to deletion or withdrawal rules.
- Separate **Viewing saved results** from **Model for new work**. Pin a working set of approved interpretations across runs, with provenance per item and explicit mixed-model labels. Changing any selector, restarting, reviewing or exporting saved rows never queues inference. Offline reads remain subject to access controls. Compare saved runs locally; a missing comparison shows “Not run,” never an automatic request.
- **Process new material** skips already interpreted units across model changes. Key coverage by project, scope, source version, exact relevant passage and context, speaker map, target voice and stage, not current model. Track exact execution identity separately including prompt, schema, parser and provider/model revision. Never relabel a reused result as a new model's work. Verify permissions before reuse.
- **Changed inputs:** flag only affected units and dependent summaries as stale; show what changed. Do not silently rerun on a prompt edit, source correction or upgrade. **Reinterpret selected** lists affected passages, cost and curator for confirmation, then creates a sibling version. New synthesis may use saved findings without rereading raw text. Keep old approvals attached to their specific revisions.
- **Recovery:** durable per-unit commits and unique job identities; resume confirmed unfinished work only. Reconcile ambiguous external calls before retry. Include interpretation history, working-set pointers and provenance in backup/restore. A withdrawn source invalidates its descendants regardless of cached results.
- **Acceptance test:** process 10 synthetic passages with mock Astra; switch to another model, switch back, recreate the container, open stats, compare saved results and export approved rows: **zero additional inference calls**. Add two unrelated passages: preview 10 reused / 2 new; confirm only two passage calls. Explicitly reinterpret one with a second profile: one new call, both readings intact, approval not inherited. Test offline access, correction, refusal and revoked grants separately.

## 6. Source handling and permissions

Before retaining content, require authorization for the source, target, purpose and processing destination. Fail closed for unknown scope or veto. Separate permission to archive, analyze, derive examples, include exact text, and export. Use an explicit project boundary; fictional biography is not personal history. Raw private conversations are not training targets. No source can authorize itself.

- **Observatory:** reference opaque source and event IDs; analyze only explicitly eligible evidence through the contract below. Do not turn retention ratings into a training priority. Exclude unresolved, seed, superseded, protected-pending and withdrawn material. Preserve meaningful contrary evidence for review rather than averaging it away.
- **Discord:** start with a documented exported JSON dialect and sample schema, not a live bot. Preview channels, author mapping, reply links, message groupings, edited messages, missing parents and exclusions. Other speakers provide authorized context only. Unknown authors go to review. Use de-identified derivatives only where authorized.
- **RP logs:** support structured JSONL and previewable speaker/turn parsing for text or Markdown. Map narrator, player, character and out-of-character text. Mark uncertain boundaries rather than guessing; isolate character voice from ordinary chat.
- **Authored fiction:** split by chapter, scene, narration and dialogue. Allow specific influences such as cadence or humor without importing plot, names or biography. Distinguish an inspiration from evidence of an existing disposition.
- **Fidelity:** for eligible archived works, store original bytes with a digest and encoding; index half-open byte ranges against that immutable version. Keep normalized text and offsets separate. Check Unicode, line endings and round-trip extraction. Annotations are additive. Exact passages require independent eligibility; model summaries are not lossless. Sensitive sections can be labeled and hidden, never silently omitted. No claim that training preserves every detail.

Use bounded, streamed uploads, type/size limits and opaque local filenames. No arbitrary host paths, remote attachments or active document content. Preview permitted material before commit. Never log bodies, rejected text or credentials.

## 7. Observatory integration: a separate dependency

**Verified v0.5.0 interface:** GET /health/ready, /api/v1/status, /api/v1/records?limit=100&offset=0 and /api/v1/records/{job_id}. Record detail exposes evidence, score, links and revision; training_allowed is false. Owner authentication is required for reads other than health. The ingestion token cannot read. There is no scoped change feed. Do not ship an owner credential to Distillery or mount Observatory's SQLite database.

**First iteration:** test with invented contract fixtures and synthetic files only. A fixture is not permission to repurpose an Observatory record. A separate, approved Observatory change is required for private synchronization.

**Proposed extension:** dedicated read-only, purpose-scoped token; explicit authorization records; snapshot plus ordered change feed with stable cursor, source instance ID, revisions, corrections, withdrawals and tombstones. Serve minimal authorized evidence only. Start with manual sync, preview counts and exclusions, then confirm. No writes back to Observatory.

Apply each page and checkpoint atomically. Replayed pages are idempotent. If identity changes or the cursor expires, require reconciliation; never infer deletion from a missing page. Recheck authorization before processing and export. Block affected work when freshness cannot be verified. On withdrawal, stop queued work, invalidate dependent drafts, flag affected bundles and follow the deletion policy for stored copies. Report external downloads, backups and trained adapters that cannot be recalled automatically.

## 8. Storage, jobs and export

- **Source graph:** collections → versioned sources → events/passages. Keep speaker maps, access grants, grouping IDs and provenance separate from text. All operations stay inside a project and access scope.
- **Run graph:** immutable profiles + source manifest → jobs → observations → interpretation revisions ↔ evidence links. Record support, contradiction, scope and uncertainty explicitly. Store reviewer decisions separately from generated text.
- **Dataset graph:** approved claim revisions → example revisions → frozen export manifest. Track many-to-many lineage so one withdrawal can locate every derivative. No source identifiers or provenance prose in training rows.
- **Worker:** durable SQLite queue, one inference at a time by default, short transactions and bounded retries. Recover interrupted jobs with leases and idempotent commits. Distinguish pause, cancel, failed and finished. No transaction held across model calls.
- **Export:** UTF-8 conversational JSONL with role/content messages, train and held-out sets, counts, checksums, configuration summary and a local-only lineage manifest. Split by underlying conversation/work and derivative family before generation. Check duplicates and near-duplicates across splits, secrets, names, role order, unsupported claims and target voice. Block leaks or stale approvals. Count examples and assistant tokens separately; label estimates unless using the target tokenizer.
- **Training handoff:** test rendering with the chosen target model's chat template and assistant-only loss mask before any future training. Never assume the curator and training model are identical. Keep generated examples out of the evidence graph. Build no adapter here.

## 9. Docker and Unraid

One Python 3.13 / FastAPI service with Pydantic, HTTPX, SQLite WAL and local HTML/CSS/JS. Reuse proven libraries and compatible Observatory conventions rather than building another inference engine, dataset trainer or database service. Use Compose v2 with a Dockerfile, pinned dependencies, .env.example, .dockerignore, health check, migration command and operator guide. No external assets, GPU, Redis or Docker socket needed.

- Default loopback **127.0.0.1:8766 → 8080** (configurable); local Compose bridge by default. Optional external bridge overlay for service names such as http://observatory:8080 and http://llama-server:8080 when explicitly connected. Localhost in the container is not the host.
- Persistent /config for non-secret settings, approved endpoints and versioned profiles; /data for database, authorized source objects, job state and exports. Example host root /mnt/cache/appdata/distillery/ on a real local pool, outside mover activity. Never share Observatory mounts. Check UID/GID, available space and write permissions at startup.
- Non-root process, least privileges, explicit secret files or deployment environment, owner authentication for application routes, CSRF protection and no public binding by default. Use TLS or a tunnel for remote use. Health endpoints return no private details. Keep sensitive files and credentials out of images, logs and source control.
- Startup checks schema and settings, never overwrites edits. Liveness independent of inference; readiness reflects usable storage. Pre-upgrade cold backup: pause and drain, stop, save both complete mounts and matching version/secrets securely. Restore into empty mounts with the matching image, check integrity and test a synthetic run. Do not copy a live SQLite file alone.

## 10. Implementation order and release checks

Each phase produces a test report with **passed / failed / not run** and a portable build when runnable. Fix framework failures before advancing. Separate software correctness from model calibration: a poor semantic result is reported as such and blocks trusting that profile for private operation, not unrelated UI work.

1. **0.1 · Container foundation.** Compose, persistent settings, authentication, migrations, health, mock worker and status page. Pass: no external services required; reject invalid credentials; detect unwritable mounts; settings and seeded job survive recreation. Verify actual Docker behavior on a Docker host.
2. **0.2 · Library and provenance.** Synthetic importers, authorization checks, identity maps, source preview, immutable originals, restart-safe queue. Pass: Unicode byte ranges round-trip, duplicate events count once, unknown speakers held, vetoed payload absent, restart creates no duplicate outputs.
3. **0.3 · Curator and bench.** Profile editor, discovery, llama.cpp and OpenAI Responses adapters, per-stage model pins, spend and destination checks, schema/grammar validation, draft comparison and rollback. Pass: mock both providers, verify zero unintended calls or fallback; separately authorized live synthetic checks per provider; show timeout, refusal, malformed output, invented evidence IDs, prompt injection and over-budget input without silent success.
4. **0.4 · Interpretations.** Evidence grouping, counterexamples, revision history, stats, run comparison and review UI. Pass: run the saved-results acceptance test in §5.1; fixture totals reconcile under every filter, a repeated run does not inflate evidence, edits survive rollback, partial runs never displace current results. Browser tests desktop, phone and keyboard.
5. **0.5 · Workshop and datasets.** Draft examples, pair boundary cases, edit, approve, split and export synthetic data. Pass: every row traceable; no held-out family overlaps; stale revisions blocked; rebuilding a frozen selection reproduces row bytes. Check file reads independently of the app.
6. **0.6 · Connector and withdrawals.** Implement mock change-feed contract first. Live connector follows separately approved Observatory changes. Pass: replay, disconnect, token expiry, changed instance, correction, revocation and deletion tests; no owner login or database sharing. Label live integration untested until exercised.
7. **0.7 · Unraid handoff.** ZIP, clean install, upgrade, backup/restore, troubleshooting and security checklist. Pass on host: both Compose configurations, shared bridge, LAN via secure access, restart, recreation, disk failure recovery, cold restore and a complete synthetic walkthrough. Record host-only results separately.
8. **Private pilot · separate decision.** Review permissions, data handling, withdrawal tests and model calibration first. Start with a small authorized sample and human review. No automatic training or release. Approval for one corpus is not approval for another.

**Independent calibration report:** blind synthetic cases covering understated warmth, contextual humor, legitimate disagreement, role boundaries, ambiguous speakers, copied retellings, refusal, direct requests for advice and evidence that reverses a prior interpretation. Compare at least two readings on identical inputs. Report citation support, speaker attribution, missed exceptions, false generalizations, appropriate abstentions and coverage. Retain failures in the denominator. Reserve unseen cases for later evaluation.

## 11. Defaults and decisions to revisit

Start offline; prefer Astra for source readings once authorized. Use manual imports/sync, no source-type quotas, no automatic acceptance, and an explicit target voice per collection. Select a real Discord export dialect and target tokenizer when representative authorized samples are available. Decide later whether a second critic materially improves results, whether RP deserves a separate adapter and whether recurring sync is worth enabling. No need to decide those before the container foundation.

**References:** [OpenAI Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra), [API quickstart and billing](https://developers.openai.com/api/docs/quickstart), [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data), [Compose networking](https://docs.docker.com/compose/how-tos/networking/), [SQLite WAL](https://sqlite.org/wal.html), [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md), [TRL SFTTrainer](https://huggingface.co/docs/trl/sft_trainer). The shipped Observatory API, not a proposed endpoint, is the compatibility baseline.
