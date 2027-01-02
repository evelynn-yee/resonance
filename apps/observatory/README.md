# Observatory · owner notebook

Open `/` or `/notebook` to keep an observer’s account of what happened and
how their understanding changed. You can create a space, add starting cards
and record an invented report without a model. **The web service alone does
not interpret reports, run dreams, connect to OpenClaw or train a model.**

## Schema 22 · new mounts

Start with **two new empty, non-nested directories** for config and data.
Use a local filesystem with SQLite WAL support. The application requires FTS5. There is no
upgrade path. For [cold recovery](#cold-backup-and-restore), keep the exact
build, both mounts and your private deployment settings together. Record the
full commit and image ID. Neither a version label nor a schema number alone
identifies a compatible build.

Choose one installation:

- **Source or development beta:** follow [Fresh install](#fresh-install) below.
  This starts only the web notebook.
- **Private pilot:** use the matching source starter’s `README.md` and
  `operator-guide.md` instead, or `docs/pilot-deployment.md` in the repository.
  Its single container can also run the notebook worker and private connector
  sockets. The web ZIP does not include the pilot launcher or model installer.

## Fresh install

Use Docker Compose v2. A source build needs access to the Python base image
and PyPI. The web service needs neither a host Python installation nor a GPU.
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

Keep `BIND_IP=127.0.0.1`. Use a secure tunnel for remote access; HTTP Basic
authentication does not encrypt traffic. Never expose the service to the internet.
Only the two health endpoints are anonymous. Docker administrators can see
environment secrets. Run one web process and at most one notebook worker per space.

### Start from source

Check that the local image tag in `compose.yaml` is not needed elsewhere.
Stop on a failed build; do not run an older image against the new mounts.

```sh
docker compose config -q
docker compose build observatory
docker compose up -d --no-build --pull never
docker compose ps
docker compose logs --tail 40 observatory
```

Open `http://127.0.0.1:8765/` locally or forward that port over SSH.

### Start from a development beta ZIP

Verify the ZIP checksum before extraction. Read `BETA.txt` and follow the
mount and password steps above with separate beta paths and port 18765.
Use the supplied commit-tagged image, not a local build or stable override:

```sh
docker compose -p observatory-beta config -q
docker compose -p observatory-beta pull
docker compose -p observatory-beta up -d --no-build
docker compose -p observatory-beta ps
```

Open `http://127.0.0.1:18765/` locally or through a tunnel. Keep
`-p observatory-beta` on subsequent commands.

## Try a notebook

1. Log in as `owner`. Choose **+ New space**, use `wren` as the observer
   and add `kit` as a contact with the label `Kit`. Optional starting values are the owner’s
   background notes, not learned facts. Under **Contacts, foundations &
   linked accounts**, check the space ID and contact. No account links are
   required for a manual report.
2. Choose **+ New report**. For an invented Person report from Kit, try
   *I prefer paper maps when the trail is unfamiliar.* Use synthetic scope.
   Person means the contact spoke; Soul and Relationship require the observer’s
   own report. Confirm authority to store and process the text. A scope label
   alone does not authorize a model destination.
3. Check the receipt. **Pending is expected without a worker.** Recreate the
   web service using `docker compose up -d --no-build --force-recreate` and
   verify the same space and receipt return. Check `/health/ready` for web
   readiness, not model availability. If the notebook looks empty, check
   both mount paths and their owners before entering more data.
4. With an authorized worker, follow the receipt to its interpretation or
   review outcome. Compare the wording with the source. Correct or withdraw
   the report to fix a source error. **View & edit card** changes only the
   direct display; **Reset** removes an adjustment. Neither changes evidence.
   Pending or held updates can withhold a card.

### Notebook health

Open **Notebook health** and use **Refresh** to check intake retries, failed
receipts, review holds and the latest interpretation and dream. A review hold
alone is not a processing error. Inspect **Queue & review** or **Dreams** for
the corresponding records. The web-only build has no pilot activity feed.

The private pilot also shows service startup, recent linked reads, writer
acknowledgements and model calls by role. These are observations, not proof
of delivery. Enter optional input/output prices in USD per million tokens to
estimate this run's usage. Rates stay in the tab, and missing usage or rates
are not counted as free calls. Compare with provider billing before budgeting.

### Dreaming and review

Under **Collection, recall & dreaming**, **Dream now** asks the running worker
for an incremental pass. It can reuse unchanged work even when the dream
interval is blank. **Full rebuild** bypasses salience and reduction caches,
reconsiders all current interpretations (including archived ones) and rechecks
surviving journal candidates. It does not reinterpret or delete original
reports, change starting values or rewrite past revisions. Adjustments to learned
text expire when that card is replaced. Choose **Cancel dream** to cancel either
pending request. No button starts a worker or schedules recurring dreams.

Dreams assess salience in context and publish cited foundations and themes
alongside an owner-only journal. A previous card is never new evidence.
Optional compaction groups redundant readings behind an original example;
it is off by default and does not save disk space. Pin an interpretation to
protect it from compaction. **Restore all & turn off compaction** releases
archive links; a cold backup restore preserves the policy.

### Optional processing and OpenClaw

The private pilot starts with the web interface only. **Model setup**
(`/model-setup`) prepares commands, not credentials or live settings. The
worker needs all ten per-role model bindings. Review recipients, budget and
pending work first. Direct OpenAI calls require explicit authorization.

Test the [OpenClaw connector](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Openclaw-connector)
with `unified`, invented accounts and a disposable host. Link exact observer
and contact accounts; display names and aliases do not authenticate anyone.
Reading and writing use separate private sockets. New spaces permit recall,
but the reader is off by default. Check all linked accounts before starting
it. Collection is off by default.
**Allow capture** is for eligible human messages only. [Episode capture](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#conversation-episodes)
requires a matching plugin and writer plus **Allow episodes** to include the
final assistant reply. Pausing stops intake and processing, disables capture
and cancels a pending dream but leaves recall separate. Changing recall also
disables capture. Resuming does not reauthorize it or retract sent requests.

## Owner API and tests

Use owner authentication for `/openapi.json`. Send `X-Observatory: 1` in
addition to Basic authentication on every directory and notebook API request,
including GET. For example, this prompts for the owner password:

```sh
curl -fsS -u owner -H 'X-Observatory: 1' http://127.0.0.1:8765/api/v1/spaces
```

For the full contract see `contracts/README.md` in the matching checkout.
Run the offline suite from the app directory with Python 3.13 and
`requirements.txt` installed: `python -m unittest discover -s tests -v`.

## Cold backup and restore

Disable restarts and stop all access, including any connector, reader, writer,
worker and web service (`docker compose stop` for ordinary Compose). Verify
clean shutdown. `--stopped` is your confirmation, not a lock. The web service
uses `restart: unless-stopped`; stop it explicitly before copying state.

The maintenance commands are included in the standalone source tree. From the
app directory with Python 3.13 and `requirements.txt` installed, set `BUILD`
to the recorded full lowercase commit or `sha256:` image ID and `CONFIG_PATH` and `DATA_PATH` to the actual stopped mounts in your shell.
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
build only. Reconcile corrections, withdrawals and permissions since the
snapshot before reconnecting anything. If a check fails, leave both originals
intact and consult `docs/notebook-maintenance.md` in the matching checkout.

[Licensing](LICENSING.md) · Software: AGPL-3.0-only · Documentation: CC BY-SA 4.0
