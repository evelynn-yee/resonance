# Deploying Resonance

Prefer running one application first. Each folder is a separate Docker build
context with its own configuration and instructions:

- [Observatory](../apps/observatory/README.md) — 127.0.0.1:8765, `.env.example`
- [Distillery](../apps/distillery/README.md) — 127.0.0.1:8766, `.env.example`
- [Forge controller](../apps/forge/README.md) — 127.0.0.1:8767, `env.example`

## Optional combined pilot

On a clean checkout, create a separate `.env` **in each app directory** from
its example. Set **different** passwords and absolute local paths and create
writable mount directories as described in each guide. For Unraid, use a local
pool outside mover activity and match PUID/PGID to the mount owners.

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

This starts three services on a common Compose network. It does not pair the
desktop worker, enable a provider or connect databases. Use the individual
guides for tunnels, backups, network overlays and pairing. Stop the group with
`docker compose -f deploy/compose.yaml stop`. Preserve the project name for upgrades.

These manifests build from source. For future registry use, see
[Gitea releases](../docs/releases.md).
