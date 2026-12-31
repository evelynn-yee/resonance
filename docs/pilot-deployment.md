# Observatory · private notebook pilot

**Unreleased schema 21. No live rollout implied.** Use invented accounts on a
separate Linux host first. This is not the 0.5.1 scoring ZIP, the ordinary
`compose.yaml`, or `deploy/compose.yaml`. Use the [standalone pilot file](../apps/observatory/compose.pilot.yaml)
by itself. It publishes **no ports** and starts only the owner web service.
Nothing installs a plugin, connects a Gateway, enables collection, schedules
inference or changes existing host memory. Do not use a production profile.

## What to pin and test

Use Linux x86-64, a local Docker Engine with Compose v2 (2.24+), and a clean,
reviewed source commit. Record privately: full lowercase Git commit (64 hex here
or 40 hex for SHA-1 repositories), base image digest,
resulting image ID, Engine/Compose versions, schema, deployment settings and
which config/data pair belongs to that build. Record the exact local model
artifacts, generation settings and embedding revision separately. For the
optional host use the connector from **the same commit** (package
`0.1.0-alpha.2`), OpenClaw `2026.12.14` and Node `24.22.1` as the reference
combination. Pin and verify the host separately; no Node, host SDK, CLI,
workspace, host credentials or Docker socket belongs in the app image.

From the repository root, in a shell without exported `PILOT_*` or
`COMPOSE_*` overrides:

```sh
scripts/pilot-smoke
# Only on an approved build machine, with the reviewed full reference in BASE:
# BASE is python:3.13-slim@sha256:… (not a floating tag).
scripts/pilot-build "$BASE"
```

The smoke check uses the existing Observatory Python 3.13 environment (or
`OBSERVATORY_PYTHON`), temporary stores, real processes and Unix sockets. It
checks wrong credentials, read-before-write, a bound receipt, disablement,
rejection of a stale binding, a paused worker, shutdown and switching back to
the original pair after a second isolated installation. DNS and TCP are denied
in those processes. It checks Compose rendering with the Docker plugin or standalone `docker-compose` v2 if present; **a
skip is not validation**. This is neither a container test nor a restore test.

The build script requires Bash, Git, tar and Docker. It stages only committed
inputs, including the pilot entry point as `observatory._pilot`, and checks
imports, SQLite FTS5 and sqlite-vec in a disposable networkless container.
The build can fetch the pinned base and exact-version Python wheels; approve
sources before building. This does not guarantee byte-identical rebuilds.
Keep the tested image, compare its `docker image inspect --format '{{.Id}}'`
result before every cutover and retain its matching checkout. All four roles
use `resonance-observatory-pilot:<full commit>`, never pull, and reject a
mismatched embedded revision. A local tag alone is not proof of provenance.
Transfer the reviewed image privately if building off-host. Do not auto-update
or let Unraid auto-start old containers.

### Manual Gitea rehearsal (disposable Docker-in-Docker only)

Use [observatory-pilot.yml](../.gitea/workflows/observatory-pilot.yml), **not**
the release or publishing workflow. Review the full commit, image input and
workflow first. On the isolated `release` runner, dispatch `workflow_dispatch`
on `ci/observatory-pilot` or `main` with `revision` equal to that branch's full
64-character commit ID. If the branch-only workflow isn't listed in the UI,
the Gitea dispatch API takes the filename, branch ref and the same input. Do
not change the default branch, run arbitrary PR code or relax runner policy.
Verify the run's `head_sha`, the actual job conclusion and final rehearsal
message. A skipped job or successful dispatch alone is not a passing test.

The runner must use its own disposable Linux x86-64 DinD daemon, never the
host socket. The engine's containerized OS marker is a sanity check, not
proof of isolation. Only trusted operators may dispatch on a reviewed ref.
The job installs the Debian Docker clients and Observatory dependencies,
checks Compose, builds the digest-pinned Python base from `scripts/pilot-ci`
with `scripts/pilot-build` and verifies the resulting image ID. The build
needs outbound access to the dependency sources. No publication credentials,
model, desktop agent, plugin or production data are needed.

The job's paths need not exist on the daemon. A one-shot helper creates a
random empty `/tmp/obs-smoke-…` directory **on the disposable daemon** with
only `CHOWN` added back to set ownership. Further probes run as 1000:1000
with no network, capabilities or Docker socket. They use the same built
image, synthetic keys and local Unix requests. The controller runs the
original Compose file, checks image, health, ports, network and revocation,
recreates the services on two mount pairs and switches back. It stops the
services, backs up, validates and restores the original pair, then reopens
the restored notebook with fresh keys. The original receipt must still be
pending, capture and recall off, processing paused. There is no inference.

Cleanup checks that the project's containers and network are gone before
removing fixture contents. On success it also removes the temporary image
tag. The empty directory and build cache are discarded with the daemon.
On interruption or failed cleanup discard the isolated runner and daemon;
never prune a shared engine. A pass is not a test of Unraid filesystem
semantics. The following target-host gate remains separate.

### Required disposable container rehearsal on the target host

With an approved local Docker daemon (`/var/run/docker.sock`), the prebuilt
image, the same checkout and Observatory Python environment, run from the
repository root. Use a short, existing, private absolute scratch directory on
that host's local pool, never real mounts. Set `REVISION` and `IMAGE_ID` from
independent build records (full Git ID and `sha256:…` local image ID). Use the
dedicated non-root UID/GID; a root operator must pass both explicitly.

```sh
scripts/pilot-containers "$REVISION" "$IMAGE_ID" \
  --scratch /mnt/cache/private-smoke --uid "$SERVICE_UID" --gid "$SERVICE_GID"
```

This is deliberately **not** part of the default tests. It uses a random
Compose project, fresh keys and two disposable pairs. It checks the local
image ID, starts the real services in stages, tests all four together with the
notebook paused, checks the private network has only the worker and no ports
are published, stops them, recreates web on the other pair and switches back.
No model, plugin, provider call, image pull, host port or production profile
is needed. This is a same-build mount rollback, not a cross-version migration.
It runs `down` for its own project before deleting scratch data. On interruption
or cleanup failure inspect the printed project and path; confirm all containers
and mounts are released before removing leftovers. A successful run says
nothing about host SDK compatibility, provider quality or a real cold restore.

## Prepare one isolated installation

1. On Unraid choose a direct local pool path such as
   `/mnt/cache/appdata/observatory-pilot-a`, excluded from mover, file sharing,
   indexing and sync. Not `/mnt/user`, SMB, NFS or a build context. Require
   Unix sockets, `flock`, SQLite WAL, fsync and correct Unix modes. Use a
   dedicated **non-root** numeric UID/GID, not shared `nobody:users`. Check
   actual bind ownership with any user-namespace mapping. Never use `0777`.
2. Copy [pilot.env.example](../apps/observatory/deploy/pilot.env.example) to a
   private `pilot.env` outside the checkout. Set `PILOT_ROOT` to the absolute
   installation path, `PILOT_UID`, `PILOT_GID`, `PILOT_REVISION` and a unique
   `PILOT_INSTANCE` (e.g. `studio-a`). No passwords or tokens in this file.
   Keep each test host's project name, root, keys, account namespace, sockets,
   model network and plugin state distinct. Never mount another host's stores.
3. Create real directories as that UID, mode `0700`, under the root:
   `config/`, `data/`, `keys/`, `sockets/web/` and, only when needed,
   `sockets/reader/`, `sockets/writer/`. Start with **both** stores empty or
   a separately verified matched restore. Bind mounts refuse missing paths;
   a wrong *empty* pair can still initialize a different notebook.
4. Provision separate single-line files `keys/web` (unique random ASCII owner
   password, 16–512 printable non-space characters), `keys/reader` and
   `keys/writer` (each 32 independent random bytes encoded as 64 lowercase
   hex digits), `keys/worker` (dedicated local endpoint bearer, same printable
   limits as web). Provision only roles in use. Use owner UID and `0400` or
   `0600`; one final LF is allowed. Never reuse credentials. Each process sees
   only its own file; the launcher doesn't compare files across roles. Keep
   keys, profiles and private settings out of source, logs and data backups.
   Recreate affected containers after rotation; a replaced bind file can leave
   an old inode mounted. Rotate the matching isolated client too.

From `apps/observatory`, define a shell helper for **this** project and file:

```sh
PILOT_ENV=/mnt/cache/appdata/observatory-pilot-a/pilot.env
pc() { docker compose -p pilot-a --env-file "$PILOT_ENV" -f compose.pilot.yaml "$@"; }
pc --profile '*' config -q
pc config --services                 # web only
pc up -d --wait web
pc --profile '*' ps -a
```

Check web via `curl --unix-socket /mnt/cache/appdata/observatory-pilot-a/sockets/web/pilot.sock http://localhost/health/ready`
as the socket owner. For a browser, forward **only** that socket using a
trusted SSH account authorized to reach it, for example on the operator PC:

```sh
ssh -N -L 127.0.0.1:18770:/mnt/cache/appdata/observatory-pilot-a/sockets/web/pilot.sock user@pilot-host
```

Use `http://127.0.0.1:18770/notebook`, login `owner`. Close the tunnel when
done. This requires SSH stream-local forwarding; do not substitute a LAN
listener. Create one test space and link exact agent and human accounts.
Record its 32-hex ID as `PILOT_SPACE` in the private settings file. Keep
capture off. Web's separate scoring queue is not the notebook worker.

## Stage the optional roles independently

**Read first.** `pc --profile read up -d --wait reader`. This is unified
lookup only, with word matching and standing cards, no embedder or network.
Follow the [connector setup](../plugins/openclaw-observatory/README.md) on a
disposable, isolated OpenClaw installation on the **same kernel**. Bind only
`sockets/reader/` read-only into that client (not just the socket inode, which
changes on restart). Match the numeric UID inside the isolated client, set
`OBSERVATORY_LINK_SOCKET` to its absolute path ending in `/pilot.sock`,
privately supply `OBSERVATORY_LINK_TOKEN` from `keys/reader`, and select
`{"mode":"unified","instance":"studio-a"}` with the matching instance.
No owner key, notebook mount, writer setting, production session or shared
Gateway. Keep Discord and reviewed-profile projection off. Verify a linked
pair, unknown sender, correction, withdrawal and hidden recall on the actual
outgoing request copy. Stop on any wrong audience or attribution.

**Read-only refers to the API, not filesystem isolation.** The app opens
SQLite in `mode=rw` and maintains live WAL sidecars. The reader and writer
have read-only config but writable data; web and worker require writable
config too. All four roles must be trusted with the installation. The sockets
are `0600`, each under its own `0700` parent, not TCP or a cross-host bridge.
A compromised host or same-UID process with access to the mounts is not
contained by these controls. The client must be isolated from the host
filesystem. No role restarts automatically; after a reboot recheck mounts and
start only approved roles. An explicit service name can activate its profile.

**Writer, only after a separate decision.** For invented traffic set
`PILOT_CAPTURE_SCOPE=synthetic` and `PILOT_CAPTURE_MODE=human`; then
`pc --profile capture up -d --wait writer`. Only this space is allowlisted.
Give the client the separate read-only `sockets/writer/` directory,
`OBSERVATORY_CAPTURE_SOCKET` and its own `OBSERVATORY_CAPTURE_TOKEN` from
`keys/writer`. Enable plugin `capture` only after verifying all eligible
traffic is authorized; allow capture in the notebook **last**. No worker is
needed for a receipt. Check one accepted event stays pending. Scope is an
origin label, not consent detection. `personal` requires separate approval;
never mix it into a synthetic store. [Episodes](memory-first.md#conversation-episodes)
require stopping capture first, writer `episodes` mode, plugin `episodes:true`
and the notebook's separate episode permission. This pilot does **not**
implement a write-without-projection shadow mode.

**Worker, only after a separate processing decision.** Pause the notebook
first. Review all pending data, existing requests and downstream retention.
Use exactly one worker for the selected space. This stack supports one
pre-authorized, authenticated, local llama-compatible router serving both
`/v1/chat/completions` and `/v1/embeddings` on `http://pilot-model:8080`.
It must not forward externally. Use a dedicated container on the private
internal bridge only; no published ports, other networks or shared model
service. HTTP is plaintext within that trust boundary. Verify membership,
firewall and isolation on the target host; `internal: true` does not protect
against the host or other attached containers. Do not start if unavailable.

- Place `profile.json` under the root (same ownership/mode as keys), e.g.
  `{"url":"http://pilot-model:8080","model":"fixture-model"}`. Use the
  actual approved model ID. Optional `context`, `tokens` and `timeout` apply
  to the local profile. The same model handles interpretation and review;
  no Gateway, cloud fallback or ambient provider credentials.
- Set `PILOT_PROCESS=local`, `PILOT_EMBED_MODEL`, `PILOT_EMBED_REVISION`
  (stable artifact label), and `PILOT_REFLECTION_LIMIT` (1–100000 new
  reflection generations per hybrid dream, **not** intake, scoring, embedding,
  time or money). Leave `PILOT_DREAM_SECONDS` empty for no periodic dreams;
  an explicit notebook request still counts. If approved set an elapsed
  interval of 1–31536000 seconds; a due cycle may start immediately on resume.
- `pc --profile process create worker` creates the private `pilot-a_models`
  network without running the worker. Attach the approved local model service
  with alias `pilot-model` on that network, check its readiness separately,
  then `pc --profile process start worker`. Check `pc --profile '*' ps -a`.
  Worker health checks the per-space lock, **not** model quality or progress.
  Socket health checks readiness or expected unauthenticated denial, not a
  successful authorized turn. Review the notebook and explicitly resume only
  after approval. Resuming does not restore capture.

## Disable, stop and roll back

- **Immediate isolation:** stop the optional services, even if the web UI is
  unavailable: `pc --profile '*' stop writer reader worker`. Allow the worker
  to finish shutdown (four-minute grace; a forced stop is not a clean backup).
  Disable the isolated plugin and remove its socket mounts and credentials.
  In the notebook stop capture, pause processing and hide recall. These are
  distinct: pause alone leaves recall; stopping capture does not drain or
  erase the queue. Set scope and processing back to `off` in `pilot.env`.
  Remove stopped optional containers with `pc --profile '*' rm -f writer reader worker`
  after verifying shutdown; `start` otherwise reuses their old configuration.
  Disconnect the separately managed local model from the bridge. Confirm
  sockets no longer answer and no host request uses the connector. Already
  delivered data and in-flight model calls cannot be recalled.
- **Cold stop:** close tunnels, `pc --profile '*' stop`, and verify all roles
  exited with `pc --profile '*' ps -a`. Preserve a [verified cold backup](notebook-maintenance.md) of
  both mounts and the matching build. Never delete WAL files, edit schema
  numbers, reuse a running mount, or treat `down` as backup. A version change
  belongs on a verified offline copy, never in a service startup command.
- **Cutover rehearsal:** on disposable mounts, save a distinctive notebook
  and an invented receipt. Recreate web and reader, verify the same space and
  receipt, repeat disablement and test a cold restore. Repeat on the intended
  Unraid pool and isolated host with the pinned images; confirm modes, bridge
  membership, no published ports, restart behavior and revoked access. Do not
  infer readiness from the process tests alone.
- **Rollback:** stop the candidate and its client. Preserve that pair for
  investigation. Switch back to the previous checkout, image ID, settings,
  plugin and matching untouched or cold-restored config **and** data pair,
  never just an older binary. Check permissions, links and grant state; a
  backup can resurrect stale grants or previously withdrawn material. Rotate
  credentials, reconcile withdrawals and review pending work with web alone.
  Re-test read-only before any further opt-in. Changes since the snapshot are
  not automatically replayed. Leave all optional services off on uncertainty.
