# Observatory · one-container Unraid starter

For a **new, disposable notebook with invented data**. Not an upgrade or a live
OpenClaw connection. The `observatory` service runs the owner UI and supervises
any enabled reader, writer and learning worker. No other app container is needed.
The optional model server is not bundled. No ports are published.

Use the **private source starter** made by `scripts/pilot-package`, not a
web-only archive or the raw `deploy/` directory.
In the extracted `observatory/` folder this file is `README.md`; the matching
runbooks are `operator-guide.md` and `maintenance.md`. Verify the archive and
full revision against the supplier's independent build record before use.

## First start

1. Extract the folder to a private location outside the data directory. Keep
   `build/.dockerignore`. Use Linux x86-64, Docker Engine, Compose v2.24.4+,
   Bash, `mountpoint` and OpenSSL. Use a fresh host shell with no exported `PILOT_*` or
   `COMPOSE_*` overrides. Don't combine with another stack. Ensure project name
   `observatory-pilot` is unused. No Git or host Python needed.
2. Choose a mounted local pool and dedicated non-root UID/GID. **Replace the
   examples**. The helper rejects UID 99 and GID 100. The path
   `/mnt/cache/observatory-test-a` must not exist yet.
   Exclude it from shares, mover, indexing and sync. Never use `/mnt/user`.
3. Run from the extracted directory as an authorized administrator. Stop on
   any error. The build downloads a pinned Python base and dependencies, tests
   imports and SQLite extensions locally and prints an image ID. Save that ID
   with the revision and base digest. The builder refuses an existing tag;
   do not delete or retag an earlier image to bypass that check.

```bash
bash build-image.sh
bash setup.sh /mnt/cache 23001 23001
docker compose config -q
docker compose config --services  # observatory, nothing else
docker compose up -d --wait
docker compose ps -a
```

`setup.sh` only prepares a fresh folder, independent random keys and one `.env`.
It refuses an existing folder or `.env`. On failure inspect partial outputs;
do not overwrite an installation. Don't rerun setup for restarts. If you
already used the earlier starter, leave those mounts alone; see operator-guide.md.
Check locally as the socket owner or authorized administrator:

```bash
curl -fsS --unix-socket /mnt/cache/observatory-test-a/sockets/web/pilot.sock http://localhost/health/ready
```

Expect `{"status":"ready"}`. From your PC, substitute an SSH account allowed
to reach that socket, your host and your pool name:

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18770:/mnt/cache/observatory-test-a/sockets/web/pilot.sock user@unraid-host
```

Open http://127.0.0.1:18770/ while connected. Login: `owner`; the
password is the single line in `keys/web` under the new test path. Read it
privately. Ctrl+C closes the tunnel. If SSH forwarding is unavailable, use
the health check; do not change socket permissions or expose a LAN port.

## Everyday use

These commands assume the default web-only configuration. With an overlay,
include `-f compose.yaml` followed by **one** of `-f compose.pilot-model.yaml`
or `-f compose.pilot-openai.yaml` on every command, including stop and teardown.

- Start: `docker compose up -d --wait`. Stop: `docker compose stop`, then
  `docker compose ps -a` to confirm exit 0. `docker compose down` removes
  the container but keeps the bind mounts. It is not a backup.
- Change `.env`, then `docker compose up -d --force-recreate --wait` to apply.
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

This source starter is not a prebuilt image. Running it is not a substitute for
the separate full host rehearsal and cold restore. The included reference docs
also describe repository-only scripts and links. Cold maintenance requires a
matching Python environment, not just this Compose setup. Retain the source,
settings, actual image and its ID, and a verified cold backup of both mounts.
Keep credentials separate; provision fresh keys and sockets for a restore.
