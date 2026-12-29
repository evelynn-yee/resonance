# Observatory · Unraid handoff

**Unreleased source, schema 18.** Published **0.5.1** is the synthetic scoring
pilot, not this notebook build. Version strings and the local Compose image tag
have not been bumped. Record the exact build; do not use a registry override
or a floating image for this upgrade. For the published pilot, follow the
README bundled with its release instead.

Observatory runs one FastAPI web service with SQLite WAL and two bind mounts.
It does not train models or send data to Distillery. Choose a workflow:

- **Dashboard** (`/`): run 18 preset cases offline or configure a llama.cpp
  scoring profile and review Inbox jobs. This sandbox does not feed the notebook.
- **Memory notebook** (`/notebook`): manage observer spaces, contacts and
  linked accounts, queue original reports and inspect the resulting memories.
  Processing needs a separate worker. Compose starts neither that worker nor
  an OpenClaw reader or writer. Collection is off by default.

Use invented examples for trials. Keep authorized personal data outside the
checkout. A scope label is **not** a network control: Inbox sends evidence to
its active scorer and the notebook worker sends text to its configured models.
Check saved prompts and destinations first. The included prompt is a generic
demo; no private scoring policy, credentials or model weights are included.

## Upgrade to schema 18

**Breaking change.** Fresh databases have no manual card tables or archives.
On upgrade the owner service migrates the root and each registered space. It
preserves existing notebook evidence, revisions, controls, dream history,
identities and account links. It clears retired reader grants and preserves
historical manual data and settings in read-only `archive_*` tables. Nothing
is imported from these tables into the notebook, even before its first dream.
The archives still contain sensitive data. There is no online editor or reader
for them.

1. Record the exact old build, Compose project, mount paths, instance name,
   diagnostic ID, active profile, known job and space IDs. Check destinations
   and drain or pause sandbox work before shutdown; pending jobs can resume.
2. Disable the connector. Stop **all readers and writers**, including private
   sockets, workers, scheduled jobs and the owner service. Make and verify a
   [paired cold backup](#cold-backup-and-restore) with the matching old build
   **before** first startup. Rehearse on isolated copies, never production data.
3. Use a clean source directory and the previous project name, UID/GID, port
   and absolute mount paths for the intended pair. Never share mounts between
   builds. Configure the owner password as for a fresh install. Keep old and
   new environments separate, including worker credentials.
4. [Start](#start) only the owner service. Check the markers and all spaces,
   then stop it and verify the migrated pair with the new build. If migration
   or verification fails, keep everything stopped. Do not mix migrated and
   unmigrated spaces. Review links, capture and recall permissions, pending
   work and model destinations before reconnecting matching components.

**Rollback:** stop everything again. Restore **both** pre-upgrade mounts from
one verified backup into empty locations with the matching **old build** and
environment. Verify those copies before starting. Keep the migrated data
separate. Never downgrade in place or restore just one mount. Later writes
are not present in the backup.

<a id="person-card-experiment"></a>
<a id="card-library--unreleased-development-version"></a>

### Historical card experiments

The offline Person Card prototype and subsequent library tested how to
separate reports from an observer's assumptions. Both are retired. A name
change in today's directory updates metadata, not evidence. Only screened
notebook records can support a current card.

### Coming from Asterkeep

Keep the filename `asterkeep.db`. The service, image and module are now
`observatory`. Compose accepts `ASTERKEEP_PASSWORD` and `ASTERKEEP_INGEST`
when the new variables are unset. Prefer `OBSERVATORY_PASSWORD` and
`OBSERVATORY_INGEST`; use `user` for the human origin on new submissions.

## Memory notebook

Choose **+ New space** for a stable observer ID. In **Contacts & linked
accounts**, add local contacts, then link the observer's agent account and
partners' exact accounts. Display names and aliases do not authenticate anyone.
Use **+ New report** for original wording only. Person means the contact's
report; Soul and Relationship require the observer's own report. Confirm
permission for storage and all configured processors. Inspect receipts,
queue outcomes, interpretations, understandings, cited cards and dream runs.
Correct or withdraw the source rather than editing a derived card.

Under **Collection, recall & dreaming**, pausing stops intake and processing,
clears capture and cancels a pending dream, but leaves reads separate. Hiding
recall also disables capture. Resuming or showing recall does not re-enable
capture. These controls do not start services or recall requests already sent.
The dashboard pause is independent.

For an isolated development setup, see the [worker and connector guide](../../docs/memory-first.md)
and [owner API](../../contracts/README.md#external-identity-mapping) in the
matching Resonance checkout. Only plugin mode `unified` with an explicit
`OBSERVATORY_RECALL=unified` on the reader is supported. Old modes fail closed.
Do not enable it on a production profile.

## Fresh install

Use Docker Compose v2+ with build access to Python's image and PyPI. No host
Python or GPU needed for the web service. Keep the extracted source outside the two mounts. Copy
dotfiles too. In apps/observatory or the standalone directory run `cp -n .env.example .env`.
Set `OBSERVATORY_PASSWORD` to a unique random ASCII password of 16+ characters
(e.g. generate locally with `openssl rand -hex 24`). Log in as `owner`. Restrict
access with `chmod 600 .env`. Never post it or a rendered Compose config.
Match PUID and PGID to your directories
(check `id nobody`; 99:100 is an example). Pick the actual local Unraid pool,
not /mnt/user, SMB or NFS, and keep live appdata out of mover activity. Only
for NEW paths, adjust and run as administrator:

    install -d -m 0750 -o 99 -g 100 /mnt/cache/appdata/observatory/config /mnt/cache/appdata/observatory/data

The example binds 127.0.0.1:8765 on Unraid. Use a secure tunnel, or set BIND_IP
to your Unraid LAN address on a trusted private network. HTTP Basic auth is NOT
encryption: prefer TLS or a tunnel, never expose this service to the internet.
Only the two health endpoints are anonymous. Docker administrators can see
environment secrets. Run one web process and at most one notebook worker per space.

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

After draining or pausing work, stop the connector, every private reader,
writer and worker, and the owner service. Disable automatic restarts. Copy
**both complete mounts together**, including `spaces/`, WAL/SHM files and
ownership. Secure the matching build, Compose files and environment with the
backup. Example for default paths and a new private directory on a separate
device (adjust both paths for existing installations):

    docker compose stop
    base=/mnt/cache/appdata/observatory
    dest=/mnt/backup/observatory-$(date +%Y%m%d-%H%M%S)
    mkdir -m 0700 "$dest" && cp -a "$base/config" "$base/data" .env "$dest/"

Check every copy succeeded. Keep the backup intact. Restore both directories
to fresh paths for verification. In an isolated Compose project with the
**matching build** and credentials, point `CONFIG_PATH` and `DATA_PATH` at
those copies. Confirm the paths and exact image before running:

    docker compose run --rm --no-deps observatory python -m observatory.verify

The verifier does not migrate. Use the pre-upgrade verifier for old backups,
not this branch's verifier. Schema 18 checks the registry and spaces, SQLite
integrity, foreign keys, memory indexes and referenced profiles. Stop on any
error. Before starting a restored service, check destinations, permissions and
links (a backup can restore revoked access). Check the instance name, diagnostic
ID, active revision and a known job, then run a new diagnostic. Keep optional
processes disconnected until you have tested a synthetic correction and withdrawal.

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
