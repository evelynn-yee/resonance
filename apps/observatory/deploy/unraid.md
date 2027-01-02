# Observatory · one image on Unraid

Use the verified Observatory **ZIP and matching registry image**. No local
Docker build, Git, Python, or second application image is needed. Choose the
`beta` kit from `develop`, `stable` kit from `main`, or a new numbered release.
In the repository only, substitute the selected channel (`beta`, `stable`
or `release`) for the uppercase placeholder in the project and folder names.
This is already done in the packaged README.
The old 0.5.1 release is **not** compatible. Never reuse its data or keys.

Start with invented data. The one service runs the notebook and supervises
optional reader, writer and learning processes. Models and the OpenClaw host
are separate. Nothing is connected by default. No host ports are published.
Keep the ZIP, checksum, `REVISION`, pulled image ID and private settings.

## First start

1. Check the ZIP against its `.sha256` before extracting to a **new private
   folder**. In `observatory/`, compare `REVISION`, the `PILOT_REVISION` in
   `pilot.env.example` and the publisher's full commit. `compose.yaml` already
   pins the exact image. Never substitute a rolling alias or another checkout.
2. Use Linux x86-64, Docker Engine, Compose v2.24.4+, Bash, `mountpoint` and
   OpenSSL. Use a fresh shell without `PILOT_*` or `COMPOSE_*` overrides.
   Check the Compose project `observatory-CHANNEL` is unused. Do not combine
   stacks. The `PILOT_*` settings control roles in this image, not another image.
3. As an authorized administrator, choose a mounted local pool and dedicated
   non-root UID/GID. **Replace the examples**. Do not use UID 99 or GID 100.
   `/mnt/cache/observatory-CHANNEL` must not exist yet. Exclude it from shares,
   mover, indexing and sync. Never use `/mnt/user`. Stop on any error.

```bash
bash setup.sh /mnt/cache 23001 23001
docker compose config -q
docker compose config --services  # observatory, nothing else
docker compose pull
image=$(docker compose config --images)
docker image inspect --format '{{.Id}} {{index .Config.Labels "org.opencontainers.image.revision"}}' "$image"
# Check the printed revision against REVISION and record the image ID before continuing.
docker compose up -d --no-build --pull never --wait
docker compose ps -a
```

`setup.sh` only prepares a fresh folder, independent random keys and one `.env`.
It refuses an existing folder or `.env`. On failure inspect partial outputs;
do not overwrite an installation. Don't rerun setup for restarts. If you
already used the earlier starter, leave those mounts alone; see operator-guide.md.
Check locally as the socket owner or authorized administrator:

```bash
curl -fsS --unix-socket /mnt/cache/observatory-CHANNEL/sockets/web/pilot.sock http://localhost/health/ready
```

Expect `{"status":"ready"}`. From your PC, substitute an SSH account allowed
to reach that socket, your host and your pool name:

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18770:/mnt/cache/observatory-CHANNEL/sockets/web/pilot.sock user@unraid-host
```

Open http://127.0.0.1:18770/ while connected. Login: `owner`; the
password is the single line in `keys/web` under the new test path. Read it
privately. Ctrl+C closes the tunnel. If SSH forwarding is unavailable, use
the health check; do not change socket permissions or expose a LAN port.

## Everyday use

These commands assume the default web-only configuration. With an overlay,
include `-f compose.yaml` followed by **one** of `-f compose.pilot-model.yaml`
or `-f compose.pilot-openai.yaml` on every command, including stop and teardown.

- Start: `docker compose up -d --no-build --pull never --wait`. Stop: `docker compose stop`, then
  `docker compose ps -a` to confirm exit 0. `docker compose down` removes
  the container but keeps the bind mounts. It is not a backup.
- Change `.env`, then `docker compose up -d --no-build --pull never --force-recreate --wait` to apply.
  Restarting alone does not reload settings. No auto-start on reboot.
- `PILOT_READER=off`, `PILOT_CAPTURE_SCOPE=off` and `PILOT_PROCESS=off` are
  intentional defaults. The owner notebook is available; nothing is connected.
- For optional functions see `operator-guide.md`. Use `.env` and `compose.yaml`
  in place of the checkout's `pilot.env` and `compose.pilot.yaml`. Processing and semantic recall
  each require an explicit network override. See **Per-role models** in `operator-guide.md`
  for `bash set-model.sh` and local, mixed or direct OpenAI settings. The
  outbound override affects the entire container. Never put API keys in `.env`.
  All enabled processes share one container and stop together.
- `PILOT_PROCESS=roles` requires all ten bindings, including for an all-local
  worker. Set `PILOT_SPACE` and `PILOT_EMBED_REVISION`. Leave `PILOT_DREAM_SECONDS`
  blank for intake and requested dreams only. The worker reuses exact eligible
  work in memory; `PILOT_FULL_EVERY=10` refreshes the reduction cache after ten successful cycles, not the salience scores. Change
  `PILOT_DREAM_REVISION` when model behavior changes. The default 512-call
  `PILOT_REFLECTION_LIMIT` excludes intake, scoring and embeddings. Set spending
  controls separately. Processing does not authorize sending live recall cues.

Read `notebook.md` for the notebook walkthrough. Startup does not replace
the separate full host rehearsal and cold restore. The included reference docs
also describe repository-only scripts and links. Cold maintenance requires a
matching Python environment, not just this Compose setup. Retain the source,
settings, actual image and its ID, and a verified cold backup of both mounts.
Keep credentials separate; provision fresh keys and sockets for a restore.
