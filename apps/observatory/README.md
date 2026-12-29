# Observatory 0.5.1 · Unraid handoff

> Memory-first development path: [setup, scheduled consolidation and synthetic example](../../docs/memory-first.md). Off by default; do not enable on a production profile.

What deserves to be remembered? Run observations through a scoring and review queue.

[Resonance](https://gitea.evelynn.dev/binary-star-labs/resonance/src/branch/main/README.md) · [Architecture](https://gitea.evelynn.dev/binary-star-labs/resonance/src/branch/main/docs/architecture.md) · [Contracts](https://gitea.evelynn.dev/binary-star-labs/resonance/src/branch/main/contracts/README.md)

A single-container memory processing lab. FastAPI, SQLite WAL, a
durable queue and optional llama.cpp inference and OpenAI card requests. Nothing connects to OpenClaw,
reads conversations, trains a model or enables unattended private retention.
Development builds accept personal observations for local experiments. Keep
them outside the checkout, use only authorized endpoints and check any saved
scorer prompts that still describe all inputs as invented. No private rubric, pins, credentials or model weights are in the image.
The shipped prompt is a generic demo, not the protected scoring policy.

The personal data options described here require the development source,
not the published 0.5.1 image. A data label is not a network setting:
Inbox sends to the active scoring endpoint. Adding a memory directly in
an agent space stores the report locally without calling a model.

## Coming from Asterkeep

Observatory continues the Asterkeep 0.5.0 pilot. The Compose service,
image and Python module are now `observatory`. The file **asterkeep.db** stays
unchanged. Keep both original absolute mount paths for a migration, including
when following the backup example below; its sample paths are for new installs.
Use fresh, separate mounts and another port to run a comparison instead.

Compose accepts legacy `ASTERKEEP_PASSWORD` and `ASTERKEEP_INGEST` when their
new variables are unset. Prefer `OBSERVATORY_*` (also for direct Python runs,
including CONFIG and DATA). Old clients may still send `X-Asterkeep: 1`.
Use `user` for the human origin on new submissions; old stored labels are not rewritten.
Stop the old service and take a cold backup before testing on copies.

## Upgrade from 0.1.0 or 0.2.0

1. In the old project, record the instance name and a diagnostic ID if available.
   Stop it with `docker compose stop`. Back up both complete bind mounts, the
   previous source, and .env before changing anything. See Cold backup below.
2. Extract into a clean folder. Preserve the existing Compose project name
   (use `docker compose -p OLD_NAME` if needed). Copy your previous .env with
   the same **absolute** CONFIG_PATH and DATA_PATH, UID/GID and port settings.
   Do not run two instances against the same mounts.
3. **New requirement:** add OBSERVATORY_PASSWORD to .env. Use a unique random
   ASCII string of 16+ characters (e.g. generate locally with `openssl rand -hex 24`).
   The username is **owner**. Restrict .env permissions, e.g. `chmod 600 .env`.
   Never post the file or the full rendered Compose config.
4. Follow Start below. This development branch migrates schemas 1–15 to 16 on first boot. Existing
   settings, diagnostic IDs and jobs should survive. Check these before use.
   Running old code on the migrated database is not a rollback.

For rollback: stop this release, restore the matching pre-upgrade mounts into
separate empty folders and point the old source and environment at those copies.
Keep the newer data intact. The old release cannot see changes made after backup.

## Card library · unreleased development version

**Local experiment.** Starting this code migrates the database to schema 16.
Use empty directories or stopped test copies, never operational mounts. To try it
from this directory after development setup, in a fresh shell:

    t=$(mktemp -d)
    export OBSERVATORY_CONFIG="$t/config" OBSERVATORY_DATA="$t/data"
    export OBSERVATORY_PASSWORD=$(openssl rand -hex 18)
    printf 'Temporary owner password: %s\n' "$OBSERVATORY_PASSWORD"
    .venv/bin/python -m uvicorn observatory.main:app --host 127.0.0.1 --port 18765 --no-access-log

Open http://127.0.0.1:18765/cards as **owner** on the same machine. Use Ctrl-C
to stop. The test data remains in the temporary directory until removed.

1. **Try example** creates a new synthetic agent, three cards and three retained
   example records, without inference. On Soul choose **Run example rules** for
   the mapmaking statement. On Person use "Call me Kit." On Relationship use
   "You are my mentor." Other combinations skip. **Review or revise** compares
   the source and current value. Approve or dismiss. Try editing an entry.
2. **New card** opens or creates a perspective by exact, case-sensitive IDs.
   Each observer gets one Soul. Person and Relationship require another ID,
   human or agent. To see the reverse direction, create it separately. Never
   identify people by display name. Use **+ Add field** for the first fact
   and **+ Add fact** for another independent claim in that field.
3. Assign only authorized, direct KEEP records with origin self
   (Soul) or user (another speaker). The owner attests the speaker, not the
   model. Person and Relationship share assignments within one direction.
   Withdrawal hides dependent readings and edits, including history, without
   erasing stored data. Corrections require a new assignment. Independent
   manual entries remain; review them separately. Clearing retains history.
4. **Optional**: with explicit permission to send the selected evidence, activate
   a JSON Schema llama.cpp profile in Profiles. Check the destination before
   **Ask directly**. Each confirmed request sends one observation plus fixed
   card-type instructions and schema, not IDs, card history or scoring prompt.
   The profile supplies endpoint, model and generation limits. Requests are
   synchronous, serialized with scoring; busy, paused or changed profiles
   can require a manual retry. Activity refreshes every four seconds while
   visible. Failures and abstentions never modify the card. No auto-retries.
5. Inspect **Change history** and **Interpretation history**. Owner entries
   are labeled even when accepting an unchanged suggestion. There is no
   live agent connection, automatic identity matching, multi-source synthesis,
   model training or write to agent instructions. This small test library
   loads the full owner view, not a paginated production data set.

## Interpretation vectors (schema 15)

Migration adds an empty per-database index, not a data export or backfill.
See [interpretation recall](../../docs/openclaw-connector.md#local-semantic-expansion)
for explicit per-space indexing, privacy, model revision and reader settings.

## Rejected echoes (schema 14)

Choose **Agent spaces → a space → Rejected echoes** to inspect newly submitted
derived material that was refused as evidence. Search by claim, person, field or
origin. Claims without exact matches come first, then the most repeated ones.
Compare the wording with up to five original reports or open the card. The
number of reports in a field does not mean they support this claim. A paraphrase
may also be reasonable without an exact match. There is no confidence score.

The log retains the last 250 authorized derived submissions in each space,
including their text. Rejections are diagnostics, not observations. Clearing
this log does not change cards. Nothing is backfilled. No live listener captures
edits to host profiles or model turns; only the scored endpoint feeds this log.
Storage vetoes, unauthorized input, low-scoring PASS events and ordinary review
dismissals do not enter it. Refresh the panel with **Reload**.

## Evidence and blind review (schema 13)

Submit only direct reports in **Add memory**. Record whether a choice was
spontaneous, suggested or followed a reminder, if known. The label does not
change its importance. A card entry, edited wording and subsequent readings
of the same event share the same original. Distinct IDs alone cannot prove
independence; the trusted caller must not relabel a retelling as a fresh report.
Existing reports keep their original IDs; no speculative historical merges.

In a space, open **Reconsider** on an approved understanding. Review the
reports before **Blind second opinion**. Changed evidence, pending direct reports,
disputes and a 30-day check are surfaced in the reflection queue on refresh.
Use the manual option before broader or consequential use. No timer or automatic
provider call. The interpreter sees original active reports for this dimension
or time window, including pending or disputed evidence labelled as such. It
never sees the old interpretation in pass one. The second request compares
readings; it cannot change a card. Read both and check the sources before
keeping or retiring the earlier interpretation. A previous approval cannot
be revived after a correction or withdrawal via this panel. Resolved snapshots
are not re-run. Missing cited reports hide the review. Over 12 events or 5,500
UTF-8 input bytes, the review stops instead of silently dropping counterexamples.
A disagreement is held out of reply context, not erased. A fresh reading can
still be wrong. Use normal synthesis to propose a replacement.

### Agent spaces

Use **Agent spaces** on the dashboard or open `/spaces` in the same test
instance. The original `/cards` library and dashboard Inbox remain separate
owner tools. An upgrade never infers ownership or copies existing observations.
An Observatory agent is configured here, not discovered from another system.

1. **New space** → invent an agent ID like `rook`. It gets one Soul Card,
   its own database and independent Card model settings. The service owner
   administers all spaces; issued readers cannot browse them. Provider
   destinations, credentials and the model lock are service-wide.
2. **Add person** → choose a stable ID like `kit` and a display name. This
   creates both Person and Relationship cards. Edit identity to rename or
   add search aliases. The same label can describe different IDs. Neither
   labels nor aliases transfer access or link observations.
3. **Add memory** on a card. Choose Invented example or Personal observation. Use the date the experience happened, not
   today's date for a late arrival. On Soul, enter the agent's self-report;
   on Person, what the person told the agent; on Relationship, the agent's
   own experience with that person. **Save report** adds routine reports
   directly. Tick **Review before adding to card** to hold a report. When
   held, use **Review or revise** and **Approve value**. Boundaries, uncertain
   fields and competing preferences wait for review. No model calls on save.
   Every entry needs an assigned source. A reviewed
   correction stays linked to the original. Withdrawal removes card use,
   not the stored observation or independent copies.
4. Try these four invented Relationship reports exactly, one per entry:
   - Trust, 60 days ago: *I felt safe admitting a mistake.*
   - Comfort, 30 days ago: *I could disagree without fear.*
   - Tension, yesterday: *I felt tense after our argument.*
   - Affection, today: *I was relieved when we spoke again.*
5. **Try offline synthesis** in each period. These are fixed examples,
   not model predictions. Check the linked evidence. Approve, dismiss,
   replace or retire a hypothesis. Withdraw the newest report: the recent
   interpretation disappears while the longer bond stays visible.

**External identities** (schema 12). Use invented IDs in a test space:

1. Select the Soul Card → **External identities**. Link the responding agent,
   e.g. harness `paper`, instance `stage`, type Agent, account `bot-17`.
2. On a Person or Relationship Card, open the same control. Link a human or
   agent sender, e.g. `paper` / `stage` / Human / `contact-52`. To recognize
   the same contact elsewhere, link another account from another harness or
   installation to that same local identity. Use the actual stable account ID for a local link, never a credential.
3. Repeat the contact link in a second observer’s space only if intended.
   The same sender can have different local IDs and different reviewed cards.
   Links do not follow names, aliases or labels. Use **Unlink** to correct a
   mistake, then explicitly link the account to its intended identity.

This is owner-managed routing, not a login or a read grant. It doesn't create,
merge, update or delete memories. Existing installations start with no links.
The registry lives in the owner database; restore both mounts together and
review links after restoring an old backup, which can bring old links back.
See the [resolver contract](../../contracts/README.md#external-identity-mapping).

**Current atmosphere** uses the last 14 UTC calendar days including today.
**Enduring bond** uses older, still-valid reports on at least two distinct
days. This is a pilot cutoff, not a psychological claim. The experience
date never changes on edit. Optional fact validity dates determine whether
a report still applies, not which period it belongs to.

Each period selects up to eight distinct approved, non-tentative reports,
preferring different dimensions then recency. A disputed report blocks
its period. Duplicate wordings and repeated use of one source cannot count
twice. Each dimension still has its own timeline and optional interpretation.
The two periods synthesize reports directly, never those interpretations.
For non-example synthesis, **Suggest understanding** requires configured
models and confirmation. In addition to the usual field input, the Tier 2
interpreter gets dimension and experience date for each selected report.
It can abstain. Review remains mandatory. No score or reciprocal feeling
is assumed. A change can invalidate a review; no automatic re-generation.

**Developmental history** combines current reports from both periods. The
eight slots prioritize the endpoints, then marked moments, then gaps in
time. Review the dated list. Changes need two independent days, including
the first and last selected days. Try *I kept my sketches private.* then
*I invited them to see a rough draft.* on separate days on a new card.

**Possible turning point** is a separate review of the latest marked report.
In its editor, mark *I felt profoundly relieved when they defended my work.*
and try offline synthesis. One moment can matter without proving a pattern.
A mark is a reviewer's choice, not a model finding. A dispute in either
period blocks both cross-period views. Older marks remain in the timeline.
An interpretation can be mistaken even with valid citations. Compare its
reader-visible sentence to the dates and reports: check for both inflation
and understatement, missing qualifications, and mistaken reciprocity.

**Soul development** uses the same dated selection and marking rules on
self-reports only. Use Convictions for beliefs, Developing interests,
Intellectual influences, Open questions and Aspirations for their distinct
purposes. An influence can be independent; a challenge need not persuade.
Try *I counted only totals.* followed by *I started checking rates as well.*
on different days in a fresh Soul card. Run the offline example in
Developmental history. Then try marking *I felt startled when a rate reversed
my ranking.* and use Possible turning point. An approved Soul interpretation
stays in the owner view. It never goes to the relationship reader.

**Compare perspectives** shows up to three newest current, non-tentative
reports per card, excluding fields with open disputes. Select a person by ID
to navigate the three accounts in this space. This is not an assertion that
reports are related. Similar ideas, matching dates, gratitude or affection
do not establish who changed whom. There is no copying between cards.

**Reflection queue** updates on refresh. Jump to reports, drafts, eligible
personal fields (including Soul) and relationship views. Steps are optional;
choose each call and review separately. A dismissed or retired draft stops
being suggested for that snapshot; a skipped call leaves no record. Changed
evidence can prompt a new review. Neither summaries nor generated replies
become observations. Preview, then **Record next experience** opens a blank
form for another report. Do not paste a model inference back as
evidence. This is an owner-driven cycle, not background ingestion.

**Private reply context** previews what a reader can see for this exact
pair. An optional focus adds one relationship dimension. A reader can select
any dimension of that relationship, not just the preview selection. **Issue
reader** replaces any existing token. Treat it like a password: shown once,
expires in one hour or at service restart; revoke it here sooner if needed.
Use loopback or authenticated TLS. See the [contract](../../contracts/README.md#observatory-agent-spaces--schema-16-development).
The offline [study protocol](tests/influence.md) exercises hypothetical
transfer with fixed notes. The synthetic host rehearsal in
`observatory/rehearsal.py` tests explicit channel, conversation, sender, agent,
audience, provider, focus, purpose and consent checks on mock metadata. It
re-reads the existing capability, keeping only the focused interpretation,
boundary and focus reports. This is not authentication. A caller can construct
mock envelopes; do not expose them. Cadence plans use an external clock and
usage count, default to zero calls and schedule nothing. The stopped-copy
check requires an independent per-space withdrawal ledger, not one restored
from backup. It flags withdrawn grants, not outdated corrections or erased
bytes. No real ledger, downstream invalidation or backup purge is implemented.
No live chat integration exists. The service cannot verify that a token holder
really is in a private conversation or that invented observations are true.

**Backup:** stop the service and copy both full mounts together, including
both `spaces/` subtrees. The matching verifier checks registered databases
and their agent markers and linked subjects. Do not mix different backups, serve a child as the
owner database, or point any experiment at real state. A missing or mismatched
registered database blocks startup rather than silently creating a replacement.
Restore the entire matching backup, not individual files.

### Dated facts and consolidation

Try adding *Collects maps* and *Draws coastlines* to Interests. Give the
first an end date in the past: it moves under **Past** without erasing it
or changing the second fact. Add a future start date for a plan, or check
**Disputed** to withhold an unresolved claim from the current summary.

- The reviewer sets optional **Valid from** and **Valid through** dates
  (inclusive calendar days, compared to UTC). Blank is unbounded. The
  recorded date is when the fact was entered, not when it became true.
  Unknown starts stay unknown, including on upgraded cards. The old
  single-value history stays history, not a list of simultaneous facts.
- **Edit** corrects one fact, preserving its source and recorded date.
  To record a genuine change over time, end one fact and add the next.
  **Clear** removes a fact from the timeline, not its revision history.
  Approving a proposal adds a separate fact; it never closes another one.
- Exact repeats share a heading within their time/status group. Each
  supporting entry retains its own dates and provenance. Repetition is
  not a confidence score. Different active preferred names are held for
  review, not settled by whichever was recorded last. Mark other
  disagreements manually. Keep contextual exceptions in the wording.
- The short preview is rebuilt on read from approved current wording,
  not generated by another model. It shows up to three distinct claims,
  counts omissions and never clips a condition mid-claim. Tentative
  proposals remain labeled. Past, upcoming and disputed entries stay
  separate. Withdrawal removes dependent facts from the next view and
  preview, but cannot retract independent entries or erase storage.

### Understanding · a hypothesis, not another fact

Try it offline: create a Soul card, add **A lighthouse keeper** to Identity,
then **+ Add fact** → **Chart maker** in that same field. Select **Try
offline synthesis**. This exact pair has a scripted navigation example.
Follow the links to check both facts. Approve or dismiss the draft. End
either fact in the past and the interpretation disappears on refresh.
Upgrading adds empty storage, not interpretations.

For other examples, configure Card models below. **Suggest understanding**
asks the Tier 2 interpreter directly, once, after confirmation. It receives
only the type, field and numbered current wording shown, plus fixed instructions
and schema. No automatic calls, router, dates, other fields, raw evidence, IDs,
previous interpretations or history. Wording itself can contain identifying
details: check the destination before sending. Both configured providers must be available.

- Requires 2–8 distinct, non-tentative current groups in one field, at least
  two sources and no active dispute. Manual entries count separately; these
  checks cannot establish independence or recognize every paraphrase.
- The interpreter can abstain. It must cite at least two different groups
  with separate support. Check the meaning and exceptions yourself: valid
  references do not prove the conclusion.
- Approval replaces the prior understanding, never the facts or their
  preview. Dismissing a new draft keeps the approved interpretation. Retire
  it to stop displaying it. Neither draft nor approval feeds new synthesis. Current approved readings can
  reach reply requests in the opt-in [connector](../../docs/openclaw-connector.md).
- Revisions, changes to visible support or crossing a validity boundary in
  this field hide stale results, including drafts. Request a new review if
  needed. Hiding is not erasure: old rows and backups can retain text.

### Two-tier card review

Open **Card library → Card models**. Set each provider and model ID independently.
Saving the pair does not activate a scoring profile, validate a model against a
server or send data. **Clear roles** disables live routing. The separate direct
llama.cpp and offline controls still work. Try **Run example rules** for an
offline walkthrough: the exact demo name takes the short path; Soul and
Relationship go to the scripted interpreter. These are fixtures, not predictions.

- **llama.cpp**: set the trusted server's exact origin in `LLAMA_ORIGIN` (no
  path or trailing slash). This also pins the dashboard's llama.cpp requests.
  Set `LLAMA_KEY` if needed; outside Compose set `LLAMA_KEY_ORIGIN` too.
  Choose a served ID that supports JSON Schema. Limit: 384 generated tokens.
- **OpenAI**: disabled by default. Only after authorizing external processing
  and cost, set `OBSERVATORY_ENABLE_OPENAI=yes` and `OBSERVATORY_OPENAI_API_KEY`
  in the protected Compose environment (direct Python: `ENABLE_OPENAI=yes`
  and `OPENAI_API_KEY`). Use an API model ID with strict structured output
  support on the Responses API, not a gateway alias. Fixed HTTPS origin,
  store=false, 2048 output tokens including reasoning. This is not a guarantee
  of zero retention. No spending ledger or budget enforcement in this pilot.
- Apply changed environment settings by recreating the test container. Keys
  are not card settings. Never paste secrets into model IDs.

**Route evidence** asks for confirmation covering both destinations. Each
call has a 60-second client timeout. The router sees the selected
observation even if it flags it as sensitive. Use only data permitted at
**both** destinations. No background ingestion, automatic retries or provider
fallback. The router can:

1. Propose an exact quote for a routine Person name, preference or interest.
   A substring check cannot prove speaker, meaning or scope. Review all three.
2. Skip unsupported observations.
3. Escalate once. Only the original observation and fixed card instructions
   and schema go to the interpreter; no first-pass claims or card history.
4. Flag for human review without a proposed value or second call. Inspect
   the source, withdraw if needed, or dismiss the flag. A flag is not consent.

The activity list records the route and requested model labels. Failures never
become writes. Withdrawal stops future use, not already transmitted requests.
See the [remaining work](../../ROADMAP.md#card-memory-before-live-use).

## Person card experiment

From `apps/observatory` with the development environment installed:

    .venv/bin/python -m observatory.card_demo

This scripted example creates temporary settings and a temporary database,
prints three views of the same relationship and removes the temporary files.
It doesn't use configured mounts, a model or a network. In contrast, **starting
the application** on this branch upgrades its database to schema 16. Use clean
test directories or a stopped copy, not an operational installation.

The trusted fixture binds a retained observation to one observer and one
speaker. No earlier records are assigned automatically. The card references
source IDs and is recomputed on read. Corrections invalidate the old source;
the replacement needs its own assignment. Withdrawing card use leaves the
original record intact. An explicit claim is a report, not verified truth.

The interpreter recognizes only the invented phrases in the demo. Two distinct
request events suggest a feedback pattern; conflicting role statements remain
disputed until resolved. There is no account matching, authenticated multi-user
access, general language understanding, agent recall, or training export.
The Python functions are internal test code, not access controls.

## Fresh install

Use Docker Compose v2+ with build access to Python's image and PyPI. No host
Python or GPU needed. Keep the extracted source outside the two mounts. Copy
dotfiles too. In apps/observatory or the standalone directory run `cp -n .env.example .env`.
Set OBSERVATORY_PASSWORD as above. Match PUID and PGID to your directories
(check `id nobody`; 99:100 is an example). Pick the actual local Unraid pool,
not /mnt/user, SMB or NFS, and keep live appdata out of mover activity. Only
for NEW paths, adjust and run as administrator:

    install -d -m 0750 -o 99 -g 100 /mnt/cache/appdata/observatory/config /mnt/cache/appdata/observatory/data

The example binds 127.0.0.1:8765 on Unraid. Use a secure tunnel, or set BIND_IP
to your Unraid LAN address on a trusted private network. HTTP Basic auth is NOT
encryption: prefer TLS or a tunnel, never expose this service to the internet.
Only the two health endpoints are anonymous. Docker administrators can see
environment secrets. Use one worker per database.

## Start

    docker compose config -q
    docker compose up -d --build
    docker compose ps
    docker compose logs --tail 40 observatory

Open http://YOUR-UNRAID-IP:8765/ for a LAN bind, or the forwarded local address
for a tunnel. Log in as owner. Readiness tests the application and storage, not
the model. No active profile is expected initially.

### Connect an existing llama.cpp server

Either use your host LAN address and llama.cpp's published port, or attach to
the existing user-defined Docker bridge. For the bridge set SHARED_NETWORK in
.env to its exact name and use the following form for **every** command:

    docker compose -f compose.yaml -f compose.network.yaml config -q
    docker compose -f compose.yaml -f compose.network.yaml up -d --build

Use the server's Docker network alias and internal port, e.g.
http://llama-server:8080. Localhost inside Observatory is not the model container.
Optional LLAMA_ORIGIN locks scoring to one exact origin (scheme, hostname, port,
no /v1, no trailing slash). Set it if using LLAMA_KEY: that key is sent only
to this origin. Do not put credentials in URLs or profiles. No proxy inheritance,
redirects, cloud fallback or model installation. With no origin lock, the owner
can choose a destination in Profiles. Verify it before every live experiment.

### Operator workflow

1. **Overview:** Rename instance and Run check. Note the check ID. Check 18 cases
   runs preset scores locally; expect 18/18, including 11 retained records,
   two REVIEW and two PROTECT (four open assessments). Repeated runs reuse IDs.
   These are not model accuracy numbers.
2. **Profiles:** enter a URL, Find models, select the intended ID (the first
   suggestion may be an embedding model). Review the exact prompt. Save draft
   writes one working copy; keep working profiles out of uploads.
   Validate live tests a hidden constraint and one synthetic response. Activate
   repeats validation and saves an immutable snapshot. A successful response
   validates format, not judgment. The active pointer and history are in SQLite;
   drafts and content-addressed revisions are under /config. Do not edit a
   revision in place. Restore the original file or activate a new validated copy.
3. **Test bench:** clone active, change the KEEP threshold or prompt, and run
   one observation or 18 synthetic fixtures with Compare checked. The bench uses
   the editor's current working copy, not necessarily the saved draft. It sends
   evidence, never reference answers, and displays flags, changes, latency and raw
   output without creating jobs or records. Each comparison makes two requests,
   sequentially. The examples are generic sandbox versions, not the private suite.
   The run stops on invalid output. No tuning or selection is automatic.
4. **Output:** select either a closed JSON Schema (required fields only; no
   external references) or GBNF producing JSON. Rename or nest fields using a
   map such as {"E":"ratings.emotion"}. Update the prompt too. Routing always
   requires seven 0–3 integers, three booleans and a short reason. Unsupported
   shapes may fail validation; no unconstrained fallback. Notes are documentation.
   Threshold changes affect only KEEP, not REVIEW/PROTECT precedence.
   Roll back by selecting a saved revision. Earlier records keep their decisions.
5. **Inbox:** choose the data type for one observation or import JSONL with a `scope` on each line (`personal` or `synthetic`). For a
   reflection supply a parent job ID. A parent link does not copy its text;
   include only relevant prior evidence separately. An import is sequential
   (100 lines, 1 MB max); earlier accepted lines remain if one fails. Retry
   unmodified lines with their stable IDs. Correct conflicting IDs explicitly.
   Search and filter by UTC date, origin, outcome or revision. Click a job to
   inspect its scores, rule and links. PASS drops the working text and reason;
   this is not secure erasure of SQLite pages. Use opaque non-content IDs.
   Human assessments are separate audit notes, not automatic promotions,
   deletions or policy edits. An unresolved live REVIEW can be retried as a
   linked new job with the current profile. Neither job replaces the other.
6. Pause prevents new live work; an in-flight request may finish. Transport
   and validation failures send the item to REVIEW and pause further inference.
   Restore connectivity and Resume (revalidates). Earlier queued jobs keep their
   original server and revision. Local diagnostics and browsing still work.

### API and testing

Owner-authenticated /openapi.json describes the routes. Use X-Observatory: 1
on POST/PUT. Optionally set OBSERVATORY_INGEST to a distinct random 24+ character
token for POST /api/v1/intake only (Authorization: Bearer TOKEN). It cannot
browse, edit or override. Grant it only to an intake client trusted to submit data to the configured scorer.
With an active profile, this example prompts for the owner password:

    head -n 1 examples.jsonl | curl -fsS -u owner -H 'X-Observatory: 1' -H 'Content-Type: application/json' --data-binary @- http://127.0.0.1:8765/api/v1/intake

Expect 202 and an id. GET /api/v1/jobs/ID reports status. The older /api/v1/jobs
POST is for preset case IDs, not live inference. The separate host-only
observatory.submit module is a mock diagnostic; its privileged overrides are not
available over HTTP. Run the integration suite from the source folder in a
Python 3.13 environment with requirements.txt installed:

    python -m unittest discover -s tests -v

For optional live evaluation, use only a trusted local llama.cpp endpoint.
Run `python -m observatory.evaluate --url http://127.0.0.1:8080 --model MODEL_ID`
in the same environment. This sends the generic demo prompt and built-in
synthetic cases only. It does not accept external policy bundles.

### Cold backup and restore

Pause and drain live work if applicable (let pending jobs finish before pausing).
Stop the service. Copy the **entire** config and data directories together,
including SQLite WAL/SHM files if present, with ownership intact. Keep the
matching .env and source snapshot securely with the backup. Do not copy a running
database file by itself. Example for the default paths, using a new, private
backup directory on a separate device:

    docker compose stop
    base=/mnt/cache/appdata/observatory
    dest=/mnt/backup/observatory-$(date +%Y%m%d-%H%M%S)
    mkdir -m 0700 "$dest" && cp -a "$base/config" "$base/data" .env "$dest/"
    docker compose start

Check the copy succeeded and save the source snapshot separately. To restore,
keep the original stopped, copy the backed-up directories to fresh paths,
restore matching credentials and update CONFIG_PATH and DATA_PATH to the
copies. Use the matching Compose files. Use the matching verifier (0.5.1 for schema 4, the original card experiment for 5, the initial library for 6, two-tier review for 7, timelines for 8, field understanding for 9, original spaces for 10, reflection for 11, identity links for 12, blind review for 13, rejected echoes for 14, legacy interpretation vectors for 15, this branch for 16):

    docker compose build
    docker compose run --rm --no-deps observatory python -m observatory.verify
    docker compose up -d

Verification checks settings, SQLite integrity and foreign keys, draft and
referenced profiles. Only start if verification passed. A restored queue may
resume pending work; check destinations before starting. Compare instance name,
check ID, active revision and a known job. Run a new diagnostic.

### Unraid acceptance checklist (still requires Docker host)

- Build and confirm healthy. Test authenticated LAN/tunnel access.
- Verify old state and add a check. Run `docker compose up -d --force-recreate`
  and verify both the name and check ID survive.
- Connect to the separate llama.cpp container. Activate, submit a synthetic
  example and inspect the result. A valid PASS has no retained record.
- Verify rollback and old decisions. Restore a stopped backup into new paths,
  compare markers, submit another example. Do not use real private material.

Troubleshooting: missing mount → pre-create both paths and check IDs.
401 → username owner and password in the running container; recreate after
.env changes. Invalid settings → repair or restore settings.json; do not
discard the database. No models → check bridge alias, port, origin lock,
credentials and /v1/models. A listed alias can be unloaded. Invalid constraint
→ check llama.cpp build, prompt, grammar and field mapping. Context budget is a
conservative UTF-8 estimate plus response allowance, not exact tokenization;
reduce input or verify server capacity before increasing it. No auto-truncation.

[Licensing](LICENSING.md) · Software: AGPL-3.0-only · Documentation: CC BY-SA 4.0


### Optional paired conversation study

The fixed [fictional scenarios](tests/relationships.json) use prewritten
summaries, not private data or a live reader. From this app's directory
with its environment active, a configured OpenClaw Gateway and explicit
permission for the destination and any costs, run:

    PYTHONPATH=. python tests/relationship_study.py --agent AGENT --route PROVIDER/MODEL --output ../../exports/dialogue.jsonl --send-synthetic

Create the ignored exports directory first. Choose an unused output path.
This makes 32 calls, two turns per case with and without context. Choose a
configured local provider/model to test locally later. Never assume a local
endpoint cannot forward requests. A provider/model mismatch stops the run.
Score both turns together against the fixture key, with labels hidden.
