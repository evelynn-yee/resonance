# Observatory · Unraid handoff

**Development source · schema 22.** The published **0.5.1** scoring pilot does
not include this notebook. Use the README inside that release for installation.
The source version and local `observatory:0.5.1` tag still match the pilot;
neither identifies a compatible database. Record the full commit and image ID.

Choose **one** installation path:

- **Source checkout:** [Fresh install](#fresh-install) below uses the ordinary
  `compose.yaml`. It starts the web service only, on loopback port 8765 by default.
- **Development beta ZIP:** verify the checksum, read `BETA.txt` and use the
  supplied commit-tagged image, not `--build` or a stable registry override.
  Copy `.env.example` to `.env`, set a new password and prepare separate mounts
  as below, using the beta paths (`observatory-beta`) and port (18765).
  Run `docker compose -p observatory-beta config -q`, then
  `docker compose -p observatory-beta pull` and
  `docker compose -p observatory-beta up -d --no-build`. Keep that project name
  on subsequent commands. See `docs/betas.md` in the checkout.
- **Private notebook rehearsal:** use the separate pilot guide in `docs/pilot-deployment.md`
  or the source starter's own README. Its single container uses Unix sockets,
  no published ports and optional supervised processes. The ordinary web ZIP
  does not contain that launcher, its overlays or `set-model.sh`.

Observatory uses SQLite WAL and separate config and data mounts. It does not
train models or send data to Distillery. Choose a workflow:

- **Dashboard** (`/`): run 18 preset cases offline or configure a llama.cpp
  scoring profile and review Inbox jobs. This sandbox does not feed the notebook.
- **Memory notebook** (`/notebook`): manage observer spaces, contacts and
  linked accounts, edit optional [foundations](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#dream-0), queue original reports and inspect the resulting memories.
  Processing needs a separate worker. Default Compose starts neither that worker nor
  an OpenClaw reader or writer. Collection is off by default.

Use invented examples for trials. Keep authorized personal data outside the
checkout. A scope label is **not** a network control: Inbox sends evidence to
its active scorer and the notebook worker sends text to its configured models.
Check saved prompts and destinations first. The included prompt is a generic
demo; no private scoring policy, credentials or model weights are included.

## Schema 22 · new mounts

Startup never migrates a database. For a stopped schema 20 or 21 installation,
follow `docs/notebook-maintenance.md` in the matching checkout.
Preserve both stopped directories and their matching build. For a fresh install,
use **new empty paths** and create links explicitly. For a restore or upgrade,
verify the new pair and review existing links before enabling access. Never
erase old data or edit a schema number to make it load. FTS5 is required.

The four memory values are original experience, original interpretation,
mutable salience (0–100) and creation time. Supported mundane observations
are kept. Dreaming rates them in context, then writes a cited paragraph or
unknown for each card field. It never treats earlier cards as fresh evidence.
Optional compaction hides redundant readings behind an original example; it
is reversible, off by default, and does not save disk space. At first use the
trigger is 5,000 visible readings, target 3,500 and age floor 30 days. Pinning
protects an interpretation from compaction. **Restore all & turn off compaction**
releases archive links; a cold backup restore preserves the compaction policy.
Archived readings still inform future dreams.

## Memory notebook

Full dreams now use [hybrid dreaming](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#hybrid-dreaming)
by default. Check processing permissions for journal candidates before restarting.
For the earlier taxonomy use `--classic` on `run` or `dream` in a classic space.
For standalone scheduled `run`, `--incremental` selects classic unless you also
pass `--hybrid`. Supply the interval, revision, full-pass cycle and reflection
limit. The private pilot launcher always selects hybrid when processing is on.

[Episode capture](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#conversation-episodes) is experimental
and off by default. It requires **Allow episodes** rather than **Allow capture**,
plus explicit plugin and writer configuration. Use invented material only for
now. The first [evaluation](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Study-episodes) found missed
boundaries and unreliable transfer across topics.

Choose **+ New space** for a stable observer ID. You can add starting values
and a first contact at creation. In **Contacts, foundations & linked accounts**,
add local contacts, then link the observer's agent account and
partners' exact accounts. Display names and aliases do not authenticate anyone.
Use **+ New report** for original wording only. Person means the contact's
report; Soul and Relationship require the observer's own report. Confirm
permission for storage and all configured processors. Inspect receipts,
queue outcomes, interpretations, contextual scores, cited cards and dream runs.
Use **View & edit card** to adjust or hide an eligible value. **Reset** removes
an override. These edits change presentation, not evidence. Correct or withdraw
the original report to fix a source error. Pending or held updates can withhold
an affected card until review or a successful dream.

Under **Collection, recall & dreaming**, pausing stops intake and processing,
clears capture and cancels a pending dream, but leaves reads separate. Hiding
recall also disables capture. Resuming or showing recall does not re-enable
capture. These controls do not start services or recall requests already sent.
The dashboard pause is independent.

For an isolated development setup, see the [worker and connector guide](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first)
and **Owner notebook** in `contracts/README.md` in the
matching Resonance checkout. Only plugin mode `unified` with an explicit
`OBSERVATORY_RECALL=unified` on the reader is supported. Old modes fail closed.
Do not enable it on a production profile.

## Fresh install

For an ordinary **source** install use Docker Compose v2 with build access to
Python's image and PyPI. No host Python or GPU is needed for the web service.
Keep source outside the two mounts. Include dotfiles. In `apps/observatory`
or the standalone directory run `cp -n .env.example .env`.
Set `OBSERVATORY_PASSWORD` to a unique random ASCII password of 16+ characters
(e.g. generate locally with `openssl rand -hex 24`). Log in as `owner`. Restrict
access with `chmod 600 .env`. Never post it or a rendered Compose config.
Set `PUID` and `PGID` to a dedicated non-root service account. Replace the
sample shared IDs and set `CONFIG_PATH` and `DATA_PATH` to fresh private
locations. Pick the actual local Unraid pool, not `/mnt/user`, SMB or NFS.
Keep live appdata out of mover activity. Only for **new** paths, adjust and
run as administrator:

    # Replace 23001:23001 with the dedicated IDs configured in .env.
    install -d -m 0700 -o 23001 -g 23001 /mnt/cache/appdata/observatory/config /mnt/cache/appdata/observatory/data

The example binds 127.0.0.1:8765 on Unraid. Use a secure tunnel, or set BIND_IP
to your Unraid LAN address on a trusted private network. HTTP Basic auth is NOT
encryption: prefer TLS or a tunnel, never expose this service to the internet.
Only the two health endpoints are anonymous. Docker administrators can see
environment secrets. Run one web process and at most one notebook worker per space.

## Start

For the source checkout only, make sure the local `observatory:0.5.1` tag is
not needed by another installation. Stop on a failed build; do not start an
older image against the new mounts.

    docker compose config -q
    docker compose build observatory
    docker compose up -d --no-build --pull never
    docker compose ps
    docker compose logs --tail 40 observatory

Open http://YOUR-UNRAID-IP:8765/ for a LAN bind, or the forwarded local address
for a tunnel. Log in as owner. Readiness checks storage and the dashboard
queue thread, not the model. No active profile is expected initially. The ordinary
Compose service uses `restart: unless-stopped`; stop it explicitly for maintenance.

### Connect an existing llama.cpp server

Either use your host LAN address and llama.cpp's published port, or attach to
the existing user-defined Docker bridge. For the bridge set SHARED_NETWORK in
.env to its exact name and use the following form for **every** command:

    docker compose -f compose.yaml -f compose.network.yaml config -q
    docker compose -f compose.yaml -f compose.network.yaml build observatory
    docker compose -f compose.yaml -f compose.network.yaml up -d --no-build --pull never

Use the server's Docker network alias and internal port, e.g.
http://llama-server:8080. Localhost inside Observatory is not the model container.
Optional LLAMA_ORIGIN locks scoring to one exact origin (scheme, hostname, port,
no /v1, no trailing slash). Set it if using LLAMA_KEY: that key is sent only
to this origin. Do not put credentials in URLs or profiles. No proxy inheritance,
redirects, cloud fallback or model installation. With no origin lock, the owner
can choose a destination in Profiles. Verify it before every live experiment.

### Scoring sandbox workflow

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
   output without creating jobs or records. Each compared case makes two requests,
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

Owner-authenticated `/openapi.json` describes the routes. Send `X-Observatory: 1`
on writes and on **every** directory and notebook API call, including GET.
The header does not replace owner authentication. Optionally set
`OBSERVATORY_INGEST` to a distinct random 24+ character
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

Pause both live scoring and notebook work. Stop the connector, reader,
writer, worker and web service (`docker compose stop` for ordinary Compose).
Disable restarts and verify clean shutdown. A web-only restart **can process
queued scoring jobs** independently of notebook permissions. Keep network
access blocked until destinations and pending jobs have been reviewed.

Use `docs/notebook-maintenance.md` in the
matching checkout. For a standalone schema 22 source tree the same modules
are included. From the app directory with Python 3.13 and `requirements.txt`
installed, set `BUILD` to the recorded full lowercase commit or `sha256:` image
ID and `CONFIG_PATH` and `DATA_PATH` to the actual stopped mounts in your shell.
Use existing private parents and **unused** output paths outside the checkout.
Do not source `.env` or include credentials in the snapshot.

```sh
set -eu
umask 077
snapshot=/private/backups/observatory-001
restored=/private/rehearsal/observatory-001
python -m observatory.maintenance backup --stopped --build "${BUILD:?}" \
  --config "${CONFIG_PATH:?}" --data "${DATA_PATH:?}" --output "$snapshot"
python -m observatory.maintenance validate --stopped --build "$BUILD" --backup "$snapshot"
python -m observatory.maintenance restore --stopped --build "$BUILD" \
  --backup "$snapshot" --output "$restored"
OBSERVATORY_CONFIG="$restored/config" OBSERVATORY_DATA="$restored/data" \
  python -m observatory.verify
```

Stop on any error. Never delete SQLite sidecars to pass a check. Compare
`manifest_sha256` across steps and with a separately secured record. Never
start on the snapshot. Restore disables capture, not recall or queued work.
Check ownership, links, withdrawals, grants and known markers on the new pair
before repointing **both** mounts while stopped. Restore with the matching
build; the verifier does not migrate. Keep older schemas with their original
builds unless following the separate schema 20/21 upgrade procedure.

### Unraid acceptance checklist (still requires Docker host)

- Build and confirm healthy. Test authenticated LAN/tunnel access.
- Save an instance name and add a check. Run `docker compose up -d --force-recreate`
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
