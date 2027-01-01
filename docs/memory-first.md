# Reflective Observatory · isolated development workflow

**Schema 22, unreleased.** A memory records what happened and the original
interpretation. Cards record what the observer thinks now. Generalization is
intentional: a card can express a pattern not written in any single event. Do
not reconstruct missing details from it, or count it as another witness.

## Cutover and rollback

Start with empty, separate configuration and data paths. The only alternative
is an [offline upgrade of a verified schema 20 or 21 snapshot](notebook-maintenance.md)
into new paths. There is **no in-place upgrade**, auto-migration or legacy reader. Do not point this build at an existing installation,
change its `user_version` or reuse its credentials. Stop old processes, preserve
both old mounts and their matching build together, and keep old backups private.
Old and newer schema numbers and populated unversioned databases are refused.
Rollback means switching back to the old build and its paired mounts, not
opening this notebook with another version. Require SQLite FTS5, matching
web, worker and connector code. Test links and grants on synthetic accounts
before opting in. The separate scoring dashboard is not a notebook feed.

## Dream #0

In **Memory notebook → Contacts, foundations & linked accounts**, choose
**Soul foundation** beside the observer, or **Person foundation** or
**Relationship foundation** beside a contact. All fields are optional. Use
**+ Add theme** for a subject that doesn't fit a basic field, such as
*Field sketches: Small pencil maps of rivers*. Enter one idea per theme.
Save, reopen and expand **Compare with today’s card** to distinguish saved
starting values from developed ones. Older revisions are read-only; comparison
always shows today's projection, not a historical replay. Clear an active
field or remove a theme and save to withdraw it. Earlier versions remain in
the private notebook and its backups.

Saving works without a worker. It does not create a report or a dream. A
linked turn can use it immediately if recall is enabled. Keep private contact
details off Soul: it follows the observer across partners. Linked model
requests may leave this host; only enter material cleared for that destination.
Descriptions are not instructions, evidence of shared events or permission.

A learned answer replaces the corresponding starting value permanently, not
just until the next rebuild. A pending or held reading can hide starting
values temporarily. New learned themes have priority over starting themes;
by default labels match ignoring case and spacing. [Semantic matching](#semantic-theme-matching) is optional. If 15 slots fill,
trailing starting themes retire first. Unchallenged values do not expire on
a timer. See [decision 037](decisions/README.md#037--dream-0-is-a-starting-card-not-an-invented-experience).

## Deployment boundary

Use a private, owner-controlled host. The default Compose file starts the web service only.
For a separately isolated, opt-in stack see the [private pilot runbook](pilot-deployment.md).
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

**Full dreams now default to [hybrid](#hybrid-dreaming).** Before restarting
an existing worker, check authorization for the journal grouping and ranking
steps, the matching connector and the cost of full rebuilds. To keep the
previous field-based behavior on a classic notebook, add `--classic` to
`dream` or `run`. Bare `--incremental` still selects classic; use `--hybrid --incremental` for journal-aware reuse.
No provider, reporting permission or schedule is enabled by this default.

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

For independent assignments use `--model-keys /private/keys` instead of
`--profile`, `--interpreter`, `--reflector`, `--fit-with-interpreter` and
`--gateway`. Set `OBSERVATORY_EMBED_REVISION` and, only for direct OpenAI
access, `--allow-openai`. `run`, `drain`, `dream` and `reindex` accept this
mode. See [area names and credential submission](pilot-deployment.md#per-role-models).
The worker uses a 16,384 context budget, 1,024 local output tokens, 100 s local
generation timeout and the existing direct API bounds. Role bindings use the
fixed private local origin or the direct OpenAI API, never an inherited key.

**Legacy CLI mode.** Roles are process arguments, never notebook content. Choose `llama/model-name`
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
  does not reopen held receipts or override safety and number checks. In hybrid
  dreams the interpreter also receives eligible journal prose for paraphrase checks and grouping.
- `--reflector` receives scoped interpretations and source IDs, not raw
  report rows, prior card fields or recording timestamps. Hybrid selection
  also sees journal candidates and the new foundation. An interpretation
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
readings needs at least 157 batches per first pass (314 for open and
foundation together in hybrid, 628 for classic Soul) before further reduction,
review, grouping or selection. Avoid unattended runs
until a budget and scheduling policy have been tested. See the offline
[scale rehearsal](../apps/observatory/tests/dream_scale.py) and
[role and scale results](experiments/role-routing.md).

### Incremental dreaming

All CLI `dream` and `run` commands cap reflection generations at 512 by default.
Set `--reflection-limit N` even without caching to choose a different ceiling.
This is per logical dream in the running worker, **not** per day or in dollars.
No paid route or schedule is enabled by this policy. At 5,000 synthetic
readings one first build took 644 calls and would have stopped at the default;
see the [cold/warm rehearsal](experiments/hybrid-incremental.md).

Reuse is off by default. One worker, one notebook. Use explicit `--hybrid`
with the four cache flags for the journal, or omit `--hybrid` to preserve
the original classic incremental behavior. For a scheduled
`run` only, add all four flags below to the usual explicit model arguments.
Choose the cadence and budget deliberately. The revision is a non-secret
operator label for the actual model build, generation settings and transport;
restart and change it on a backend revision, even behind a stable model name.

```sh
python -m observatory.memory_worker "$SPACE" run --profile "$PROFILE" \
  --interpreter "llama/$LOCAL_MODEL" --dream-seconds 86400 \
  --hybrid --incremental --dream-revision "$ROUTE_REVISION" \
  --full-every "$CYCLES" --reflection-limit "$CALLS"
```

- The first dream is full. `--full-every 3` means full on 1, 4, 7, etc.;
  choose 2–30 cycles. Restart, pause observed by the worker, an explicit
  owner dream request or seven days since the last full cycle forces a fresh
  reflection. `dream` as a separate one-shot command is always fresh. Local
  relevance scoring has its own refresh cadence, independent of reflection.
- At most 4,096 first-pass batches from one committed generation are retained
  in process memory. Excess entries are recomputed. Reuse requires the same
  space, subject, perspective, open pass, foundation or factual field, route revision, model, generation settings,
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
- A `SourceRace` during `run` discards the entire plan. After intake drains,
  the same request can retry from scratch up to twice, at least 10 and 20
  seconds later. The original reflection cap includes all three attempts.
  Manual one-shot commands never retry. A successful attempt alone advances
  the clock. Superseding the request replaces, rather than resumes, the work.
- On a terminal failure the running worker blocks automatic dreams. Inspect
  the failed run, correct the problem and request a fresh owner dream. Intake
  continues unless paused. Restarting loses both cache and retry state, and
  can immediately start a full due cycle with a new budget; do not configure
  restart loops. INFO logging reports counts, not passages. No new permission
  to capture, change a model route or schedule repeated work is implied.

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
   invalidate the write. This default captures only human wording. Episode mode below is a separate opt-in.
   This is not consent detection. A timeout, full queue or stopped writer can
   lose a turn. Repeating the same accepted event is idempotent; a fresh WebChat
   run without a native message ID can look new. No permission for personal
   traffic is implied.

### Conversation episodes

**Development only.** Use fresh schema 22 directories and invented conversations.
Do not repoint a schema 20 or 21 worker, writer or reader at them. These are three
separate gates, all required in addition to the usual account and socket checks:

1. Set `OBSERVATORY_CAPTURE_MODE=episodes` on the writer. The default is `human`.
2. Set `"episodes":true` alongside `"capture":true` on the unified plugin.
3. Choose **Allow episodes**, not **Allow capture**, in the observer's notebook.
   Stop capture before changing modes. Pause, stop and hide clear both grants.
   Turning off capture does not erase queued material or stop a worker.

This variant stores the human text **and the final assistant reply**. A reply
may echo private information from a prompt. A session digest links exchanges.
The selected embedding service sees candidate human messages as well as accepted
readings; no raw exchange vector is persisted. The selected classifier can see
both sides. Ambiguous joins can go to the interpreter; it and the fit reviewer
also see both sides for self and relationship readings. Check those routes
before starting a worker. A syntactically valid assistant reply is not proof
of delivery, sincerity, identity, an external action or a feeling.

Run the normal worker with `--dream-seconds` for automatic card revisions.
A window closes at eight queued exchanges, after 120 seconds of inactivity,
on a notebook dream request, or immediately with CLI `drain`. `dream` alone
works on already processed evidence. Embeddings shortlist potential returns
across a detour; a continuation decision groups the same task, not every
instance of the same behaviour. Different accounts, threads and grants stay
separate. Membership is disjoint, bounded by the model context, and final:
this version has no cross-session stitching or reopening. A failed episode
never publishes half of its views. Ordinary model failures can still stall
incremental dreaming; inspect the run before requesting a full rebuild.

The notebook keeps original exchanges in owner-only event details. Each episode
can produce one reading per view, or abstain. The Person reader sees only the
human side. For Soul and Relationship the interpreter can describe the full
exchange in short free prose. The fit reviewer checks speaker attribution,
initiative and scope against the exchange, separately from the safety check.
Interpretations describe the original exchange, not a subsequent reaction.

### What a dream can add

Accepted episode and manual readings share the same review rules, scoped by
observer, subject and perspective. The default [hybrid dream](#hybrid-dreaming)
checks open passages before naming themes. It reviews original evidence but
has no separate occasion-counting pass. The following describes the **classic**
36-field comparison path, also used by bare `--incremental`. Unknown is valid.

- One open pass per evidenced Soul or Relationship deck, **before** showing
  any category choices. Neither drafts nor intermediate notes receive field
  questions. The writer can return null or short, independently cited passages.
  Neither prompt nor schema specifies a passage count. Ordinary response
  size and call budgets still apply. Separate subjects and views
  never share a draft. The writer does not see the old card.
- In a fresh call the reviewer sees one finished passage and a choice of the
  12 interpretive Soul or 9 interpretive Relationship fields, or `unfiled`.
  It cannot supply replacement prose or references. Exact normalized duplicates
  are skipped. First accepted passage per field wins. A rejected, unfiled or
  empty passage never triggers field-by-field prompting. This trades coverage
  for less prompting; the notebook does not store drafts or rejected passages.
- The source audit sees only cited interpretations and the selected question.
  It can accept a direct account, accept a reasonable present interpretation
  or reject the draft. Mixed or new interpretations carry **Reflection:** in
  the notebook and tentative recall. The label is part of the text, not a score.
- For a proposed pattern the reviewer also receives a distinct-occasion estimate
  derived from the citations without seeing the draft. A single event can
  suggest something to watch; a retelling does not establish recurrence.
- All Person fields, original assignments, history, interaction, shared history,
  unresolved uncertainty and boundaries retain factual screening and support
  review. Separate checks on uncited evidence can still veto omissions. No card
  grants permission or changes a capture or recall setting.

Only interpretations enter the next dream, never earlier card prose. The model
can still misclassify a draft, overread an assignment, or miss a correction.
Inspect sources. A reported or generated reaction is not proof of a felt state.
### Corrections and held episode readings

See [correction and attribution safeguards](correction-safety.md) for timing,
requested vs chosen details, sibling-view vetoes and false positives.

A task restriction is not an instruction to manipulate memory. The intake
reviewer still checks the entire exchange for unsafe content. In linked recall,
a pending or failed ungrouped exchange withholds Person and Relationship for
that subject. A held Person or Relationship reading withholds its own perspective,
including mentions and contextual snippets. As Soul spans all partners, its
projection excludes grant-like text rather than hiding every discovery on a
single Self hold. A newer accepted episode hides
an older card in that view until it is rebuilt. Owner records remain available
for inspection. Holds can suppress unrelated material; correct the source or
withdraw the episode rather than approving a held reading. Withdrawing a
correction may expose the previous record again.

For recognized English withdrawal wording, Person preferences and Relationship
boundaries use a separate source-selection check instead of free prose. The
reviewer may select an original accepted restriction; a second check against
all original batches can veto it. On ambiguity, return unknown. No restriction
is synthesized from an unaccepted sibling. This can displace unrelated
preferences in that field. Grant-like text is suppressed in other fields of
that protected view and as standalone search snippets. Wording checks are
conservative English heuristics; they may miss paraphrases or hide harmless
text. These measures do **not** turn any memory into authority to act. Always
check current instructions. No migration or automatic reprocessing of holds.

The normal projection still hides owner-only fields. Recheck role permissions,
reflection call limits and cost before testing; the worker can now make many
more requests per episode dream. Do not mix earlier, action-only test notebooks
with free-prose evaluation: the original interpretations are not rewritten.

A correction withdraws the **whole
episode** and creates one manual replacement, not an edited dialogue. This
retires every dependent card, including those with uncited inputs. Not secure
erasure. See [the local evaluation](experiments/episodes.md).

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
2. Each hybrid dream runs open drafting and foundation questions separately for each
   evidenced card, with only factual observations for Person. All current readings for that direction count, including
   archived ones. No old card, raw experience or held item enters that prompt.
   Reduction notes are temporary; hybrid keeps reviewed passages in the journal.
   A field is unknown or one paragraph up to 800 UTF-8 bytes with original references. Identical results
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

See [the earlier prompt design](experiments/reflection-prompts.md) and
[decisions 017–018 and 025–026](decisions/README.md) for the reasoning behind these choices.

## Verification

See [the synthetic lifecycle protocol](experiments/memory-lifecycle.md) for paired replay, a scale sweep and a separate opt-in local-model trial.

Run `scripts/test observatory` and `TEST_UNIFIED=1 OPENCLAW_ROOT=/path/to/openclaw LOSSLESS_ROOT=/path/to/lossless-claw scripts/test-openclaw`. Tests use local invented data and dummy providers. The SDK exercise verifies WebChat end-hook capture, Discord SDK read routing and an actual tool continuation. It does not establish native app-server support, real Discord capture or provider deletion. Do not use a production profile to run these checks.

## Hybrid dreaming

The default for `dream` and non-incremental `run` in this development build.
`--hybrid` and `--classic` are mutually exclusive. Both can use `--incremental`. On a compatible schema-22 classic notebook the first
successful full hybrid rebuild retires the prior card as owner history. The
journal starts from current interpretations, not old field text. No automatic
conversion at startup. Use separate synthetic spaces for comparisons.
Once a current hybrid revision exists, rebuilding with the classic path is
refused rather than silently dropping the journal. Stop the worker and return
to a separate baseline store or restore a consistent pre-trial backup for
rollback. No storage migration, scheduling or model access is implied.

- Soul: identity, designed role, values, aspirations, self-understanding.
- Person: identity, preferred name, preferences, context, boundaries.
- Relationship: nature, closeness, understanding, boundaries, interaction.

Each foundation field may stay unknown. Open discovery precedes these directed
questions. The **Private reflection journal** under Cards contains cited,
verified passages, including those not displayed on a card. Privacy here means
owner-only inspection: configured processing models still receive relevant
material. The interpreter gets eligible journal entries for paraphrase checks and grouping. The
reflector gets the candidates and new foundation values for selection. With
an explicit reflector it also reviews source fit for dream outputs. Authorize
both routes accordingly. No journal entries are independent evidence. Historic
entries can be superseded; their original verdict is not a current endorsement.
Only separately reviewed titled selections, never the journal itself, may
appear in linked recall. An entry may leave the card and later return.

The card has at most 15 ranked theme slots. Selection may abstain. A title is
not a permanent trait identifier. Owners can follow the entry's original
citations. All considered readings remain dependencies, even if not cited.
Retiring a revision withdraws its active journal too; older owner revisions
are not erased. The next hybrid dream can recover entries from the latest
retired revision only after checking surviving citations and fresh omissions.
[Journal continuity](journal-continuity.md) describes the conditions and the
non-destructive deduplication step. Review the [implementation decisions](decisions/README.md)
before adopting. No content on a card grants authority to perform an action.

### Semantic theme matching

**Optional; off by default.** Add `--semantic-themes` to a hybrid `dream` or
`run` command. With incremental reuse explicitly use `--hybrid --incremental`
and the normal cache and budget settings. For the single-container pilot,
see [local processing](pilot-deployment.md). This is not a live editor check:
save the themes, run a dream, then compare the current card and revision history.

Only enable on a notebook whose active custom descriptions may go to the
configured embedding endpoint and authored comparator (local scorer in legacy mode). This includes contacts with
no receipts. No authored wording enters learned writing or evidence review.
Learned comparisons use the configured reflector; a remote reflector can incur
additional costs. Calls count toward the reflection limit; embedding batches
are separate. No new calls on linked turns. Disabling stops future comparisons,
not past revisions. Editing a custom theme list reopens temporarily hidden
duplicates; permanent learned replacements do not revert.

*Skywatching* and *Stargazing* might become one entry. *Astrophotography*
can remain independent even with very high similarity. For two complementary
learned observations, both journal entries point to the same visible slot.
Owner descriptions never supply part of that combined text. Only the final
shortlist is considered; an empty slot need not be refilled. No semantic
threshold guarantees a correct merge. See [decision 038](decisions/README.md#038--consolidate-the-visible-themes-never-the-source-history).

Use matching builds for the worker, web UI and verifier. SQLite tables and the
linked wire format are unchanged; older schema-22 prototypes cannot validate
a two-entry journal link or a `duplicate` disposition. Keep a pre-trial backup
and its matching build, not just the schema number.
