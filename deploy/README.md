# Deploying Resonance

Prefer running one application first. Each folder is a separate Docker build
context with its own configuration and instructions:

- [Observatory](../apps/observatory/README.md) — 127.0.0.1:8765, `.env.example`
- [Distillery](../apps/distillery/README.md) — 127.0.0.1:8766, `.env.example`
- [Forge controller](../apps/forge/README.md) — 127.0.0.1:8767, `env.example`

## Optional combined source build

This starts the three web services, **not** the [supervised Observatory
pilot](../docs/pilot-deployment.md). Start Observatory with two new, empty
mounts for schema 22. Record the exact build. [Cold backup and restore](../docs/notebook-maintenance.md) use
that build only. Do not point a new build at existing notebooks.

On a clean checkout, create a separate `.env` **in each app directory** from
its example. Set `OBSERVATORY_PASSWORD` for Observatory and separate
`OWNER_PASSWORD` values for Distillery and Forge. Choose distinct absolute
local paths and create writable mount directories as described in each guide.
For Unraid, use a local pool outside mover activity and match PUID/PGID to
the mount owners.

Use Docker Compose 2.20+ with `include` support. Run from the repository root
in a clean shell: exported settings such as OWNER_PASSWORD, DATA_PATH and
WEB_PORT override per-app files and could make services share a password,
port or data folder. Do not create a shared root or deploy/.env. Stop standalone
services first. Never run two processes against one database.

```sh
docker compose -f deploy/compose.yaml config -q
docker compose -f deploy/compose.yaml up -d --build
docker compose -f deploy/compose.yaml ps
```

The services share a Compose network, not databases. This stack does not
start the notebook worker, OpenClaw sockets or Forge desktop worker. Keep
optional providers unset for an offline exercise. Use the individual
guides for tunnels, backups, network overlays and pairing. Stop the group with
`docker compose -f deploy/compose.yaml stop`. Preserve the project name on subsequent commands.

For a published application, follow its own [release ZIP and registry override](../docs/releases.md#install-a-published-version) instead.
