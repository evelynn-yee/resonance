# Reflective Observatory · isolated development workflow

**Schema 20, unreleased.** A memory records what happened and the original
interpretation. Cards record what the observer thinks now. Generalization is
intentional: a card can express a pattern not written in any single event. Do
not reconstruct missing details from it, or count it as another witness.

## Cutover and rollback

Start with empty, separate configuration and data paths. There is **no upgrade
path** or legacy reader. Do not point this build at an existing installation,
change its `user_version` or reuse its credentials. Stop old processes, preserve
both old mounts and their matching build together, and keep old backups private.
Old and newer schema numbers and populated unversioned databases are refused.
Rollback means switching back to the old build and its paired mounts, not
opening this notebook with another version. Require SQLite FTS5, matching
web, worker and connector code. Test links and grants on synthetic accounts
before opting in. The separate scoring dashboard is not a notebook feed.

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

Set `LLAMA_ORIGIN` to the approved local model origin. Use `PROFILE` to point
at private JSON with `url` (that same origin), `model` (fit and salience
checker), optionally `context`, `tokens` and `timeout`. Do not reuse a private
rubric: schema, prompts and score policy are defined in the notebook code,
not loaded from the scoring sandbox. The local profile is always required.

### Choosing model roles

Roles are process arguments, never notebook content. Choose `llama/model-name`
for a model on the approved local origin or `openai/model-name` for an
**explicitly authorized** external model. With `--gateway`, all external roles
use the configured OpenClaw Gateway. Without that flag they use the direct
API (`ENABLE_OPENAI=yes` and privately injected `OPENAI_API_KEY`). There is
no automatic fallback between transports or models. A task tier selects a
model, not a provider-specific thinking setting. Check cost, retention and
permission for each role **before** starting the worker.

- `--interpreter` receives each raw report separately. A second, stateless
  fit/safety check sees the report and its proposed reading on the local
  profile, or on the intake model if `--fit-with-interpreter` is set. That
  switch adds a raw-source call and is not an independent-model review. It
  does not reopen held receipts or override safety and number checks.
- `--reflector` receives scoped interpretations and source IDs, not raw
  report rows, previous cards or recording timestamps. An interpretation
  can still quote an entire report. This role handles temporary reduction,
  eligibility, writing, evidence checks, omissions and distinct occasions.
  **Omitting this flag** preserves the existing split: the interpreter
  reduces and writes during dreams; the local profile reviews those claims.
- The local profile always scores salience and redundancy against neighbouring
  readings. Embeddings cover interpretations and card fields, not raw rows.

For a one-shot dream using separately authorized roles (stop other workers
first; use the same arguments on `drain` to process pending reports):

```sh
python -m observatory.memory_worker "$SPACE" dream --profile "$PROFILE" \
  --interpreter "$INTAKE" --fit-with-interpreter --reflector "$DREAM" --gateway
```

For existing local-only operation, with no change to routing:

```sh
python -m observatory.memory_worker "$SPACE" run --profile "$PROFILE" \
  --interpreter "llama/$LOCAL_MODEL" --dream-seconds 86400
```

Batching limits request size, **not total spend**. A full pass over 5,000 short
readings incurs at least 157 first-pass requests per field (2,355 across
15 Soul fields) before further reduction or review. Avoid unattended runs
until a budget and scheduling policy have been tested. See the offline
[scale rehearsal](../apps/observatory/tests/dream_scale.py) and
[role and scale results](experiments/role-routing.md).

### Incremental dreaming

Development option, off by default. One worker, one notebook. For a scheduled
`run` only, add all four flags below to the usual explicit model arguments.
Choose the cadence and budget deliberately. The revision is a non-secret
operator label for the actual model build, generation settings and transport;
restart and change it on a backend revision, even behind a stable model name.

```sh
python -m observatory.memory_worker "$SPACE" run --profile "$PROFILE" \
  --interpreter "llama/$LOCAL_MODEL" --dream-seconds 86400 \
  --incremental --dream-revision "$ROUTE_REVISION" \
  --full-every "$CYCLES" --reflection-limit "$CALLS"
```

- The first dream is full. `--full-every 3` means full on 1, 4, 7, etc.;
  choose 2–30 cycles. Restart, pause observed by the worker, an explicit
  owner dream request or seven days since the last full cycle forces a fresh
  reflection. `dream` as a separate one-shot command is always fresh. Local
  relevance scoring has its own refresh cadence, independent of reflection.
- At most 4,096 first-pass batches from one committed generation are retained
  in process memory. Excess entries are recomputed. Reuse requires the same
  space, subject, perspective, field, route revision, model, generation settings,
  question, schema and ordered source IDs and values. A change to an uncited
  member still invalidates that group. Removing an early item can shift every
  later group. There is no guarantee of savings for small or reordered decks.
- The worker checks the current snapshot before reuse. Withdrawing or correcting
  a source still retires the dependent card immediately. Obsolete RAM references
  are pruned on the next worker pass, not synchronously across processes. All
  applicable merges, writing, eligibility checks and evidence reviews are fresh.
  Reuse does not fix mistakes in an intermediate note.
- `--reflection-limit` (1–100000) caps new reflection calls per dream, across
  all subjects and fields. It is not a dollar limit. Excludes intake, salience,
  embedding and retrieval. Preflight rejects a first pass known to exceed the
  cap before scoring. Later calls depend on the answers; the cap can still
  interrupt a dream after some calls have been spent. Budget for a full cycle.
- Failure, including cancellation or a source race, discards reuse and blocks
  automatic dreams in that worker. No partial revision or clock advancement.
  Check the failed run and remedy its cause. Request a full dream in the
  notebook to resume, or restart the worker with corrected settings. A restart
  is cold and can immediately trigger a full dream if due. Remove all four flags
  to revert to ordinary operation. Intake continues unless separately paused.
  At INFO level, successful incremental dreams log only full/reuse and call
  counters, never text. No database migration or new connector permission.

### Worker lifecycle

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

An explicit dream request is serviced by `run` when idle even without a periodic interval; it is not a scheduler change. Success (including zero revisions) advances the clock. Failed attempts log an error class and do not advance it. Inspect pending/review rows before assuming background work has finished. A retry requires an exhausted operational error; a substantive hold cannot be approved into evidence. Correct or withdraw the source to resolve a held interpretation. A correction is atomic: rejected intake leaves the original unchanged. Withdrawal logically retires descendants, not every historical copy.

After an offline restore **keep all connectors and workers stopped**. Review restored account links and permissions, including previously revoked ones, queued requests and raw reports. Verify the stopped stores with the matching release, check the embedding model/revision against the configured one, and explicitly reindex if needed. The offline verifier checks internal index consistency, not which service will start. Recheck links, cue routing, read/write isolation, and a synthetic correction before reconnecting. Never infer consent from an old backup.

## Trusted manual example

With a disposable `finch` contact already defined, pass one JSON object on stdin to `python -m observatory.memory_worker "$SPACE" submit`:

```json
{"event":"demo-1","subject":"finch","scope":"synthetic","origin":"user","authorized":true,"text":"I fold an example out of scrap paper before I try expensive paper."}
```

A second observation might involve trying scrap fabric before cutting silk.
The current card could now say “They may try inexpensive material before
committing.” This is a conclusion, not a third event. Use a new event with
`"replaces":"demo-1"` for a correction. Person receipts require `origin:user`;
`origin:self` requires `perspective:self` with the observer ID or
`perspective:relationship` with the partner ID. No attribution from wording or
implicit conversion of generated replies to self-reports. Keep synthetic and
personal histories in different spaces. Use 1–800 characters, printable text
plus newline, tab and carriage return. An explicit action receipt can be worth
retaining even without a spontaneous explanation of its importance.

## Storage and processing

- Enqueue one authorized event. Interpret independently and check fidelity and
  safety. Keep supported ordinary observations; quarantine uncertain or unsafe
  readings. Three operational failures go to review with a sanitized error
  class. No salience rejection, synthesis queue or additional pattern records.
- `memory_content` joins one raw receipt and one immutable interpretation to
  the current salience (integer 0–100; provisional 50) and creation timestamp.
  It is **private**, not the query interface. `memories` also indexes separate
  card revisions. `supports` covers every considered input, not just citations.
  Withdrawing even an uncited counterexample invalidates the dependent card.
- Vectors belong to a particular embedding model and revision. Changing either
  requires explicit `reindex`. Rebuilding reopens archives and forces score
  reassessment at the next dream. Only the current interpretations and current
  cards have vectors. Archiving does not destroy an interpretation's vector.

## Experimental lifecycle

1. Work within one observer, subject and perspective. Reassess the importance
   of each memory against up to six similar interpretations (cosine at least
   `--similarity`, default 0.56). Above 384 inputs use approximate candidate
   windows, not full pairwise comparison. Rescore changed neighbourhoods and
   refresh all every 30 successful dreams. Redundancy is a separate judgement.
2. Every dream asks every field of each evidenced Soul, Person and Relationship
   card separately. All current readings for that direction count, including
   archived ones. No old card, raw experience or held item enters that prompt.
   Batches produce temporary cited notes only. A field is unknown or one
   paragraph up to 400 characters and 800 UTF-8 bytes with original references. Identical results
   do not create a revision. References are validated; their meaning cannot be
   verified by ID checks alone. Cost grows with history and number of fields.
3. Only after reflection, optional compaction replaces no text: it hides
   redundant low-scoring interpretations from ordinary recall behind a similar
   visible original. Defaults: disabled, trigger above 5,000 visible readings,
   target 3,500, minimum age 30 days. Thresholds are soft. A pin reopens one
   member. Restore releases all links and disables compaction, without card
   changes. A new score may reopen an item even with compaction disabled.
   [Representative selection](experiments/representatives.md) describes limits.
4. Score updates, card revisions, archive links and clock advance together.
   Concurrent writes during inference abort that plan. Cancellation stops
   future calls, not an in-flight request. Repeated aborts can starve busy spaces.

See [the prompt design](experiments/reflection-prompts.md) and [decisions
017–018](decisions/README.md) for the reasoning behind these choices.

## Verification

See [the synthetic lifecycle protocol](experiments/memory-lifecycle.md) for paired replay, a scale sweep and a separate opt-in local-model trial.

Run `scripts/test observatory` and `TEST_UNIFIED=1 OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw scripts/test-openclaw`. Tests use local invented data and dummy providers. The SDK exercise verifies WebChat end-hook capture, Discord SDK read routing and an actual tool continuation. It does not establish native app-server support, real Discord capture or provider deletion. Do not use a production profile to run these checks.
