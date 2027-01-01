# Observatory · one-container Unraid starter

For a **new, disposable notebook with invented data**. Not an upgrade or a live
OpenClaw connection. The `observatory` service runs the owner UI and supervises
any enabled reader, writer and learning worker. No other app container is needed.
The optional model server is not bundled. No ports are published.

## First start

1. Extract the folder to a private location outside the data directory. Keep
   `build/.dockerignore`. Use Linux x86-64, Docker Engine, Compose v2.24.4+,
   Bash and OpenSSL. Use a fresh host shell with no exported `PILOT_*` or
   `COMPOSE_*` overrides. Don't combine with another stack. Ensure project name
   `observatory-pilot` is unused. No Git or host Python needed.
2. Choose a mounted local pool and dedicated non-root UID/GID. **Replace the
   examples**. The path `/mnt/cache/observatory-test-a` must not exist yet.
   Exclude it from shares, mover, indexing and sync. Never use `/mnt/user`.
3. Run from the extracted directory as an authorized administrator. Stop on
   any error. The build downloads a pinned Python base and dependencies, tests
   imports and SQLite extensions locally and prints an image ID. Save it.

```bash
bash build-image.sh
bash setup.sh /mnt/cache 23001 23001
docker compose config --services  # observatory, nothing else
docker compose up -d --wait
docker compose ps
```

`setup.sh` only prepares a fresh folder, independent random keys and one `.env`.
It refuses an existing folder or `.env`. Don't rerun it for restarts. If you
already used the earlier starter, leave those mounts alone; see operator-guide.md.
Check locally as the socket owner or authorized administrator:

```bash
curl --unix-socket /mnt/cache/observatory-test-a/sockets/web/pilot.sock http://localhost/health/ready
```

Expect `{"status":"ready"}`. From your PC, substitute an SSH account allowed
to reach that socket, your host and your pool name:

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18770:/mnt/cache/observatory-test-a/sockets/web/pilot.sock user@unraid-host
```

Open http://127.0.0.1:18770/notebook while connected. Login: `owner`; the
password is the single line in `keys/web` under the new test path. Read it
privately. Ctrl+C closes the tunnel. If SSH forwarding is unavailable, use
the health check; do not change socket permissions or expose a LAN port.

## Everyday use

- Start: `docker compose up -d --wait`. Stop: `docker compose down` (keeps data).
- Change `.env`, then `docker compose up -d --force-recreate --wait` to apply.
  Restarting alone does not reload settings. No auto-start on reboot.
- `PILOT_READER=off`, `PILOT_CAPTURE_SCOPE=off` and `PILOT_PROCESS=off` are
  intentional defaults. The owner notebook is available; nothing is connected.
- For optional functions see `operator-guide.md`. Use `.env` and `compose.yaml`
  in place of the checkout's `pilot.env` and `compose.pilot.yaml`. Processing
  requires an explicit network override. See [per-role models](operator-guide.md#per-role-models)
  for `bash set-model.sh` and local, mixed or direct OpenAI settings. The
  outbound override affects the entire container. Never put API keys in `.env`. All enabled processes share one container and stop together.

This source starter is not a prebuilt image. Running it is not a substitute for
the separate full host rehearsal and cold restore. The included reference docs
also describe repository-only scripts and links. Keep the source, settings,
matching image ID and both data mounts together for rollback.
