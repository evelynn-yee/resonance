# Observatory · private notebook pilot

**Fresh schema 22 installation.** Start with invented accounts on an isolated
Linux host and two empty mounts. Use `apps/observatory/compose.pilot.yaml` by
itself, not the ordinary web Compose files. It declares one `observatory`
service with **no published ports**. The owner notebook runs by default.
Reader, writer and worker are optional supervised processes in that same
container. A fresh install does not contact a model, install a plugin, enable
collection, schedule dreams or change the host’s existing memory. The Unraid
source starter has a quick start in `apps/observatory/deploy/unraid.md`.

**Reading this as `operator-guide.md` in the starter?** Start with the bundled
`README.md`. The starter renames `compose.pilot.yaml` to `compose.yaml`, uses
`.env` and project `observatory-pilot`, and includes `maintenance.md` for cold
recovery. Repository paths, the connector, tests and `scripts/` refer
to the matching checkout. Do not run the checkout setup over the starter.

## What to pin and test

Use Linux x86-64, a local Docker Engine with Compose v2 (2.24.4+), and a clean,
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
`COMPOSE_*` overrides. Before building, check that the intended tag
`resonance-observatory-pilot:<full commit>` is unused: unlike the starter
builder, `scripts/pilot-build` can replace an existing tag.

```sh
scripts/pilot-smoke
# Only on an approved build machine, with the reviewed full reference in BASE:
# BASE is python:3.13-slim@sha256:… (not a floating tag).
scripts/pilot-build "$BASE"
```

Run the smoke check as a **non-root** user with a nonzero primary GID. It
uses the existing Observatory Python 3.13 environment (or `OBSERVATORY_PYTHON`),
temporary stores, real processes and Unix sockets. It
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
result before every cutover and retain its matching checkout. The single service
uses `resonance-observatory-pilot:<full commit>`, never pulls, and rejects a
mismatched embedded revision. A local tag alone is not proof of provenance.
Transfer the reviewed image privately if building off-host. Do not auto-update
or let Unraid auto-start old containers.

To prepare a private **source** starter from a clean, reviewed SHA-256 checkout,
run `scripts/pilot-package /private/output/observatory-starter.zip` with Python 3
and Git. Use a new output path outside the checkout. The script embeds the
64-hex HEAD and the base pinned in `scripts/pilot-ci`, not a local image or the
`BASE` chosen above. Review both pins. Record a checksum separately and verify
after transfer. The recipient builds locally with `bash build-image.sh`; record
and check that build's own image ID. Packaging is not a host rehearsal.

### Manual Gitea rehearsal (disposable Docker-in-Docker only)

Use `.gitea/workflows/observatory-pilot.yml`, **not**
the release or publishing workflow. Review the full commit, image input and
workflow first. To rehearse the current development build, manually dispatch
`workflow_dispatch` on protected `develop` using the isolated `release` runner.
`main` and `ci/observatory-pilot` are also accepted. Set `revision` to the
reviewed branch tip's full 64-character SHA-256 commit ID. If the branch moves
before checkout, review the new tip before dispatching again.
If the branch-only workflow isn't listed in the UI,
the Gitea dispatch API takes the filename, branch ref and the same input. Do
not change the default branch, run arbitrary PR code or relax runner policy.
Verify the run's `head_sha`, the actual job conclusion and final rehearsal
message. A skipped job or successful dispatch alone is not a passing test.

The runner must use its own disposable Linux x86-64 DinD daemon, never the
host socket. The engine's containerized OS marker is a sanity check, not
proof of isolation. Only trusted operators may dispatch on a reviewed ref.
The job installs the Debian Docker clients and Observatory dependencies,
checks Compose and uses `scripts/pilot-build` to build Observatory **from**
the Python base pinned in `scripts/pilot-ci`. It verifies the resulting image ID. The build
needs outbound access to the dependency sources. No publication credentials,
model, desktop agent, plugin or production data are needed.

The job's paths need not exist on the daemon. A one-shot helper creates a
random empty `/tmp/obs-smoke-…` directory **on the disposable daemon** with
only `CHOWN` added back to set ownership. Further probes run as 1000:1000
with no network, capabilities or Docker socket. They use the same built
image, synthetic keys and local Unix requests. The controller checks a single running container, image, aggregate health,
ports, network and revocation, recreates that container with different roles
and on two mount pairs and switches back. It stops the container, backs up, validates and restores the original pair, then reopens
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
Otherwise both must match the caller. The full socket path including the
random scratch subdirectory must fit in 107 bytes.

```sh
scripts/pilot-containers "$REVISION" "$IMAGE_ID" \
  --scratch /mnt/cache/private-smoke --uid "$SERVICE_UID" --gid "$SERVICE_GID"
```

This is deliberately **not** part of the default tests. It uses a random
Compose project, fresh keys and two disposable pairs. It checks the local
image ID, recreates the one service in stages, tests all four roles together with the
notebook paused, checks the private network has only Observatory and no ports
are published, stops it, reopens web on the other pair and switches back.
No model, plugin, provider call, image pull, host port or live account is
needed. This is a same-build mount rollback.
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
2. Copy `apps/observatory/deploy/pilot.env.example` to a
   private `pilot.env` outside the checkout. Set `PILOT_ROOT` to the absolute
   installation path, `PILOT_UID`, `PILOT_GID`, `PILOT_REVISION` and a unique
   `PILOT_INSTANCE` (e.g. `studio-a`). No passwords or tokens in this file.
   Keep each test host's project name, root, keys, account namespace, sockets,
   model network and plugin state distinct. Never mount another host's stores.
3. Create real directories under the root as that UID, mode `0700`: `config/`,
   `data/`, `keys/`, `sockets/`. The app creates its private socket subdirectories.
   Use **both** stores empty or a verified matched restore. Missing bind paths
   are refused. A wrong *empty* pair can still initialize a different notebook.
4. Put a unique 16–512 printable non-space ASCII password in `keys/web`.
   Optional `keys/reader` and `keys/writer` must each be independent random
   32-byte tokens encoded as 64 lowercase hex digits. Keep keys owned by the
   service UID, mode `0400` or `0600`. A single final LF is allowed. Do not
   put secrets in environment files, source or data backups. Only enabled
   roles need keys, but existing unused token files can also be checked for
   conflicts. Rotate matching clients and recreate on change.

From `apps/observatory`, with a distinct unused project name:

```sh
PILOT_ENV=/mnt/cache/appdata/observatory-pilot-a/pilot.env
pc() { docker compose -p pilot-a --env-file "$PILOT_ENV" -f compose.pilot.yaml "$@"; }
pc config -q
pc config --services                 # exactly observatory
pc up -d --wait
pc ps -a
```

Check web via `curl --unix-socket /mnt/cache/appdata/observatory-pilot-a/sockets/web/pilot.sock http://localhost/health/ready`
as the socket owner. For a browser, forward **only** that socket using a
trusted SSH account authorized to reach it, for example on the operator PC:

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18770:/mnt/cache/appdata/observatory-pilot-a/sockets/web/pilot.sock user@pilot-host
```

Log in as `owner` at `http://127.0.0.1:18770/` or `/notebook`. Close the tunnel when
done. This requires SSH stream-local forwarding; do not substitute a LAN
listener. Create one test space and link exact agent and human accounts.
Copy the 32-lowercase-hex **Space ID** from **Contacts, foundations & linked
accounts** into `PILOT_SPACE` in the private settings file. Keep capture off.
This setting selects the writer, worker and semantic cue space, **not** a
restriction on ordinary linked reads. New spaces permit recall even though
no reader runs by default. Review **Collection, recall & dreaming** in every
space before enabling the reader. Isolate accounts and mounts accordingly.

## Enable functions in one settings file

For the base configuration, recreate after settings changes with
`pc up -d --force-recreate --wait`. With a model overlay include its `-f`
argument on **every** command. `restart` does not reload the env. The web process initializes the store,
then the supervisor starts any enabled reader, writer and finally worker.
The aggregate health check requires web readiness, denial of unauthenticated
requests at each enabled connector socket and the worker lock if enabled.
This is liveness, not proof of recall quality or model availability. If an
enabled process exits the unit stops with an error. No automatic restart.
All processes share the same UID, writable database and config mounts,
read-only key directory and network namespace. Separate child environments
and credentials are **not** an isolation boundary inside this application.

**Read first.** Set `PILOT_READER=on` and a unique `PILOT_INSTANCE`. Keep
`PILOT_CAPTURE_SCOPE=off` and `PILOT_PROCESS=off`. Recreate. The reader uses
unified lookup with word matching and standing cards, no network or embedder.
Follow the connector setup in `plugins/openclaw-observatory/README.md` only
on a disposable OpenClaw installation on the same kernel. Give it a read-only
bind of `sockets/reader/` (not the replaceable inode), the same numeric UID,
`OBSERVATORY_LINK_SOCKET` ending in `/pilot.sock`, `OBSERVATORY_LINK_TOKEN`
from `keys/reader` and `{"mode":"unified","instance":"studio-a"}` with matching
instance. Never mount the socket parent, owner keys, worker credentials or
stores into the client. No production session or shared Gateway. Keep Discord
and optional host integrations off. Verify linked/unlinked pairs, correction,
withdrawal and hidden recall on the actual outgoing copy. Stop on misattribution.

**Capture** requires a reader binding. Only after separate authorization, set
`PILOT_SPACE` to the 32-hex notebook ID, `PILOT_CAPTURE_SCOPE=synthetic` and
`PILOT_CAPTURE_MODE=human`. Recreate. Use a separate read-only `sockets/writer/`
bind, `OBSERVATORY_CAPTURE_SOCKET` and `OBSERVATORY_CAPTURE_TOKEN` from
`keys/writer`. Verify eligible traffic before enabling plugin `capture` and
allow capture in the notebook **last**. Verify one invented receipt stays
pending. Scope labels origin, not consent. `personal` requires separate
approval and a separate installation. For [episodes](https://gitea.evelynn.dev/binary-star-labs/resonance/wiki/Memory-first#conversation-episodes)
stop capture first, set `PILOT_CAPTURE_MODE=episodes`, recreate, set plugin
`"capture":true,"episodes":true` and select **Allow episodes** in the notebook.
Ordinary **Allow capture** does not authorize assistant replies. No write-only shadow mode.

**Processing** is independent of capture and recall. Leave `PILOT_PROCESS=off`
until you have permission to process every pending report. Pause the notebook,
keep capture off and review pending work. A worker can process existing reports
without a reader or writer. Before stopping the service, use **Model setup**
(`/model-setup`) to prepare commands in the browser. It never reads installed
bindings, handles secrets, grants access or applies settings. Review all ten
assignments and the shared origin for local models. For later changes, plan
only the affected roles.

### Read the health panel

Open **Notebook health** in the selected space, then **Refresh**. Check the
permission, the service startup result and the last observed activity separately.
A worker that passed startup can still fail inference. A linked lookup can
return no context, and a successful projection does not prove the client used
it. Only enabled, resolved lookups are counted. Writer times cover positive
and negative acknowledgements after binding validation, including idempotent
replays; authentication failures and unlinked traffic are not attributed.

Counters live only in the supervisor's shared memory. Restarting clears them.
Lookups retain at most 128 recently active spaces; under contention telemetry
can be unavailable or skip an update rather than block service. No active
probe, prompt, model name, token value or provider message is needed. The
worker and optional query embedder meter completed transport attempts by role,
including errors. Requests rejected before transport and separate CLI commands
are not counted. An in-flight request appears when it finishes.

For a rough USD estimate, enter the relevant per-million input and output
rates per role (input only for embeddings). No prices are assumed. Only
reported token counts with applicable rates are priced. The tab forgets rates
on reload, observer change or a new pilot start. This flat-rate estimate is
not a spending cap and cannot account for discounts or provider-specific fees.

### Per-role models

`PILOT_PROCESS=roles` starts a worker for `PILOT_SPACE`. Set a stable
`PILOT_EMBED_REVISION` for the selected embedding artifact. Leave the dream
interval blank for intake and owner requests only. Choose one binding per area,
even for an all-local setup. No server is bundled. The reader uses standing
cards, names and word matching unless you separately authorize [semantic
cues](#semantic-recall-independent-of-processing).

| Area | Data and task |
| --- | --- |
| `embedding` | `/v1/embeddings` for raw candidates, readings, cards and optional theme text |
| `interpretation` | Raw report or attributed episode → perspective-specific interpretation |
| `classification` | Episode boundary between a discussion and a candidate exchange |
| `salience` | Target and neighbors for salience and redundancy |
| `fit_review` | Raw source and interpretation for fit and safety checks |
| `organization` | Journal equivalence and grouping |
| `reflection` | Dream drafting, reductions and foundation writing |
| `evidence_review` | Claim, evidence, restriction, omission and direction judgments |
| `consolidation` | Theme selection and optional learned-theme comparison |
| `authored_comparison` | Optional comparisons involving owner-authored themes |

**Enter one key per area.** Stop the service first. From the extracted starter,
run one command per row with your actual key directory and approved model ID.
In the checkout the helper is `apps/observatory/deploy/set-model.sh`. These
three examples use the starter’s sample path and invented model names:

```bash
bash set-model.sh /mnt/cache/observatory-test-a/keys embedding llama/example-embed
bash set-model.sh /mnt/cache/observatory-test-a/keys interpretation llama/example-text
bash set-model.sh /mnt/cache/observatory-test-a/keys fit_review llama/example-text
```

Enter only the bare API key at the hidden prompt. Do **not** add keys to
commands, `.env`, Compose, the image, notebook records or issue reports.
The helper accepts a single line from private stdin as well. Run as the
service UID or a trusted administrator. It replaces **only** `keys/model-AREA`
atomically (mode 0600, owned by the service). Uncustomized files contain two
lines: `provider/model`, then a nonempty printable ASCII token without spaces
(up to 512 bytes). Keep the directory 0700. Provide all ten bindings even if
some features are currently disabled. The same model can use different keys
per area. To intentionally share a provider key, submit it to each relevant
area; there is no default. Never reuse a service password or a key across
providers. Do not print these files. Rotate by stopping, rerunning the helper
for that one area, then recreating; revoke the old key at the provider when
no longer needed. Exclude keys from source control and ordinary data backups.

#### Choose the model network

- **All local:** keep `PILOT_ALLOW_OPENAI=no` and use `compose.pilot-model.yaml`.
  The dedicated internal network reaches an operator-managed, bearer-protected
  llama service at `http://pilot-model:8080` by default. Use `/v1/chat/completions`
  and `/v1/embeddings` on that origin. HTTP is plaintext. Do not expose ports
  or forward data. See [custom origins](#use-another-llama-server) before
  installing keys for another destination.
- **Mixed or all OpenAI:** only with explicit approval for the selected data,
  destinations and spending, set `PILOT_ALLOW_OPENAI=yes` and use
  `compose.pilot-openai.yaml` **instead**. Direct OpenAI bindings use
  `https://api.openai.com/v1/responses` (structured output, `store=false`)
  or `/v1/embeddings`. Use direct API model IDs and credentials. The outbound
  bridge grants connectivity to the **whole container**, not just one role.
  Restrict host egress to approved endpoints before starting. Do not attach
  unrelated workloads. No host ports are published.

Use the chosen overlay on **every** command until shutdown. Stop the base
service first. For a local endpoint, create the service before starting it:

```sh
pm() { pc -f compose.pilot-model.yaml "$@"; }
pm config -q
pm create --pull never --force-recreate observatory
# Attach the approved endpoint to pilot-a_models as pilot-model and check readiness.
pm start observatory
pm ps -a
```

For mixed routing substitute `compose.pilot-openai.yaml` in `pm` and attach
llama only to the internal `models` network. In the starter replace `pm` with
`docker compose -f compose.yaml -f compose.pilot-model.yaml` (or the outbound
overlay) and use `observatory-pilot_models`. For an approved **all-OpenAI**
worker there is no local endpoint to attach. From the starter:

```sh
docker compose -f compose.yaml -f compose.pilot-openai.yaml config -q
docker compose -f compose.yaml -f compose.pilot-openai.yaml up -d --force-recreate --wait
```

Confirm the network, enabled roles and model destinations before resuming.
Resuming does not restore capture. Keep `PILOT_SEMANTIC_THEMES=off` unless
you approve sending owner-authored themes to **both** `embedding` and
`authored_comparison`. These comparisons can run even without new reports.

Missing, malformed or unapproved bindings fail startup. A failed provider call
never borrows another credential or switches providers. Readiness checks
liveness, **not** provider entitlement. Verify with disposable synthetic data
before authorizing any private data. To disconnect, follow the
[web-only reset](#disable-stop-and-roll-back).

### Per-role model limits and destinations

From the kit, with the service stopped, run
`bash set-model.sh /absolute/private/key-directory AREA provider/model [name=value ...]`.
Each command **replaces** that area's model, key, settings and destination
binding together. Repeat any overrides you want to keep; omitted settings
return to defaults. Keep bindings regular, single-link and service-owned
(0400 or 0600). Recreate after changes. A semantic reader alone needs only `embedding`, not the
ten worker bindings. The following examples are independent, not a complete
configuration:

```sh
bash set-model.sh /srv/observatory/keys embedding llama/example-map context=8192 timeout=2
bash set-model.sh /srv/observatory/keys salience llama/example-small context=8192 tokens=128 timeout=30 temperature=0 seed=42 revision=weights-r2
bash set-model.sh /srv/observatory/keys reflection llama/example-large context=32768 tokens=4096 temperature=0.3 top_p=0.9 top_k=40
# Only with explicit external processing approval and budget:
bash set-model.sh /srv/observatory/keys reflection openai/example-reasoner context=32768 tokens=4096 timeout=120 reasoning_effort=low
```

| Option | Meaning and limits | Default |
|---|---|---|
| `context` | 512–131072. Generation reserves output, 256 units of framing and the UTF-8 prompt. Payload still capped at 32 KiB. For embeddings this is a conservative per-input UTF-8 byte ceiling. | Generation 16384; no additional embedding ceiling |
| `tokens` | Output limit 16–32768; `tokens + 256` must be less than `context`, with room left for prompts and input. | llama 1024; OpenAI 2048 |
| `timeout` | HTTP seconds, 0.1–180. The cue wait budget is separate. | llama generation 100, embedding 0.25; OpenAI 60 |
| `temperature`, `top_p` | 0–2 and greater than 0 through 1 respectively. | llama temperature 0; otherwise omitted |
| `top_k`, `seed` | llama only, integers 0–1000 and 0–2147483647. | Omitted |
| `reasoning_effort` | Direct OpenAI only: `none`, `minimal`, `low`, `medium`, `high`, `xhigh`. | Omitted |
| `revision` | Nonsecret backend/weight label, 1–80 ASCII letters, digits or `_.:-`. Change when behavior changes under the same ID. | Omitted |

Embedding accepts only `context`, `timeout` and, for llama, `origin`; set its version separately with `PILOT_EMBED_REVISION`. Specify decimals with a leading digit and at most six decimal places in the installer. Settings constrain requests, not server allocation. Smaller windows can increase batches or cause a safe failure when a single source, review or prompt cannot fit. Increasing output does not lift response shape, 4096-character text, citation or storage limits. Not all providers support every generation option or combination; unsupported, incomplete or failed requests are not retried on another model. Direct OpenAI generation uses the fixed Responses endpoint with `store=false`; provider processing and charges still apply. Keep external approvals and spending controls separate, including explicit authorization for live query embeddings.

### Use another llama server

The shared setting `PILOT_LLAMA_ORIGIN` defaults to `http://pilot-model:8080`. Use only an operator-controlled, dedicated `http://` or `https://` origin (lowercase DNS name or conventional dotted IPv4, optional port 1–65535; no credentials, trailing slash, `/v1`, query or fragment). Prefer authenticated TLS outside an isolated network. A custom service can forward data: review the actual recipient, network reachability and access controls first. The direct OpenAI destination is fixed. A standalone worker uses `OBSERVATORY_LLAMA_ORIGIN`.

For example set `PILOT_LLAMA_ORIGIN=https://models.example:8443` and explicitly bind **every llama role**, including the embedding binding when local, to that exact origin using the correct key for the new server:

```sh
bash set-model.sh /srv/observatory/keys embedding llama/example-map origin=https://models.example:8443 timeout=2
bash set-model.sh /srv/observatory/keys salience llama/example-small origin=https://models.example:8443 tokens=128 revision=weights-r3
```

The operator setting selects the destination. The optional third binding line stores a strict JSON settings object and, when specified, only a SHA-256 origin pin (`origin_sha256`), not a usable URL. Unpinned llama keys are valid only at the default origin. Changing the environment alone fails closed rather than forwarding a key. Do not pass `origin` for OpenAI. To return to the default, rebind each local role without `origin`, reset the shared setting, then recreate. No host Python or jq needed.

Keep the reader and worker on the same embedding provider, origin, model and revision. Reindex before relying on a changed vector space; a custom llama origin changes the effective embedding revision. Salience cache identity uses the scorer, effective nonsecret settings, destination and revision, not the interpreter or credential. Expect reassessment after scoring behavior changes. Plan for the cost: the reflection call limit does not cover salience scoring or reindexing.

### Changing the embedding space

Changing the embedding provider, model, revision or custom llama origin can
invalidate the index. Pause processing, disconnect the connector, stop the
stack and take a verified cold backup.
**Reindex contacts a model.** It sends searchable text from current
interpretations and cards to the selected embedding service, even while the
notebook is paused. Approve that destination and cost first. A successful
reindex clears cached assessments and archive links; review results after the
next dream. It does not rewrite the original reports.

Use the matching `apps/observatory` Python environment as the service UID,
with exclusive access to a rehearsal copy and approved endpoint connectivity.
For an all-local role configuration, set the shell variables to the copied
mounts, complete key directory, exact origin, revision and space ID. The
internal Docker alias is not normally reachable from the host; run only where
the approved origin resolves to the intended server. Do not publish a port
or change the origin merely to run this command.

```sh
export OBSERVATORY_CONFIG="${COPY_CONFIG:?}" OBSERVATORY_DATA="${COPY_DATA:?}"
export OBSERVATORY_LLAMA_ORIGIN="${MODEL_ORIGIN:?}"
export OBSERVATORY_EMBED_REVISION="${EMBED_REVISION:?}"
.venv/bin/python -m observatory.memory_worker "${SPACE_ID:?}" reindex \
  --model-keys "${KEY_DIRECTORY:?}" && .venv/bin/python -m observatory.verify
```

The worker loads all ten bindings. If any use direct OpenAI, `--allow-openai`
is required on `reindex` and must be separately authorized. The pilot launcher
itself accepts only `run` or `check`; it does not translate `PILOT_*` settings
for a standalone worker command. Stop on any error and keep the original pair.

### Semantic recall, independent of processing

**Default off.** Standing cards, word search and explicit names work without a query model. The worker indexing memories does not by itself authorize sending a person's current message anywhere. To try semantic lookup with invented text:

1. Set `PILOT_READER=on`, `PILOT_INSTANCE`, the one authorized `PILOT_SPACE` (32 hex), `PILOT_SEMANTIC_RECALL=on`, `PILOT_EMBED_REVISION` and `PILOT_EMBED_MS=100` (1–150 ms). Install `model-embedding` with `set-model.sh` using the same model, endpoint and revision as the index.
2. Use the local overlay for local-only service. For **direct OpenAI cues**, the outbound overlay, `PILOT_ALLOW_OPENAI=yes` **and** `PILOT_CUE_OPENAI=yes` are all mandatory. A cloud generation role and local embeddings use the outbound overlay but keep `PILOT_CUE_OPENAI=no`. The cue switch must agree with the selected embedding provider. A reader without a worker can run with only the embedding binding and the matching overlay.
3. Recreate, test a paraphrase with no shared keywords, then hide recall and confirm no provider request. Only this space can use the cue model. Other linked spaces can still receive ordinary cards and word search. The embedding request contains the current cue, not the prior exchange. Failure or timeout can leave only lexical results and standing cards. A timeout cannot recall an already sent message. The budget is for waiting; late vectors are discarded. Check suitability before using a distant endpoint.

`PILOT_SEMANTIC_THEMES` is independent: it compares themes while dreaming, not incoming cues. Keep it off unless authored text may go to both configured recipients. To return to network-free reads, disable semantic recall and cue approval.
If you no longer need the worker, follow the [web-only reset](#disable-stop-and-roll-back)
and re-enable just the reader on the base file.

### Scheduled dreaming and cost

A running worker handles **Dream now** even with no schedule. It waits for
pending intake, then reviews the current interpretations, including archived
ones. It can reuse exact first-pass reductions and theme comparisons from its
last successful pass and valid salience assessments. No old card becomes new
evidence. Review the owner-only journal, foundation fields, themes and citations.
A successful dream records reflection calls, reused batches and reused pairs.
If a run fails, check the dream history, settings and budget before requesting
another. A terminal failure can block further automatic dreams in that worker.

**Full rebuild** bypasses the salience and reduction caches and rechecks
surviving journal candidates. It can cost more. It does not reinterpret or
delete reports, reset starting values or rewrite earlier revisions. Adjustments to learned
text expire when that card is replaced. Cancel either
pending request with **Cancel dream** under **Collection, recall & dreaming**.
Cancellation cannot recall a request already sent to a provider.

These are the defaults, not extra steps to enable reuse:

```dotenv
PILOT_DREAM_SECONDS=
PILOT_DREAM_REVISION=notebook
PILOT_FULL_EVERY=10
PILOT_REFLECTION_LIMIT=512
PILOT_SIMILARITY=0.56
```

- Leave `PILOT_DREAM_SECONDS` blank for owner requests only. To opt into
  periodic dreams, set 1–31536000 seconds since the last successful dream,
  e.g. `86400` for a day. A first or overdue dream can run immediately. The
  same reuse rules apply to owner requests and scheduled dreams.
- `PILOT_DREAM_REVISION` is a nonsecret model/transport revision (1–80 ASCII
  letters, digits or `_.:-`). Change it when behavior changes. The private
  reduction cache expires after seven days or `PILOT_FULL_EVERY` successful
  cycles (2–30). Restarting loses this cache. A periodic refresh of reductions
  is not an explicit full rebuild of salience.
- `PILOT_REFLECTION_LIMIT` caps new reflection generations per dream (1–100000),
  including retries after concurrent changes. It does **not** cap intake,
  salience scoring, embeddings or total cost. Set spending controls separately.
  Size the limit for a cold start, not just a warm dream: on 5,000 invented
  interpretations, `tests/dream_scale.py` used 644 cold reflection calls and
  172 warm with its deterministic responders and raised test ceiling. Real
  costs depend on the evidence, roles and output. A limit failure publishes
  nothing; review the budget before requesting another dream.
- `PILOT_SIMILARITY` sets the worker’s neighbor threshold (greater than zero,
  at most one), not a recall or permission threshold.

#### Standalone worker

Use the matching checkout and Python environment, not a second process beside
an active pilot worker. Stop that worker and use the same space, bindings and
`OBSERVATORY_*` environment as in [Changing the embedding space](#changing-the-embedding-space).
Set the four environment variables only; do not run `reindex` just to start a
worker. This all-local example spells out the optional overrides. Omit all
three to use the same defaults. Only `run --dream-seconds N` adds a schedule.

```sh
.venv/bin/python -m observatory.memory_worker "${SPACE_ID:?}" run \
  --model-keys "${KEY_DIRECTORY:?}" \
  --dream-revision notebook --full-every 10 --reflection-limit 512
```

For a **one-shot full rebuild** instead, stop `run` and use `dream`:

```sh
.venv/bin/python -m observatory.memory_worker "${SPACE_ID:?}" dream \
  --model-keys "${KEY_DIRECTORY:?}" --reflection-limit 512
```

`run`, `dream`, `drain` and `reindex` share an exclusive per-space lock and
require all ten bindings. For any direct OpenAI binding, add `--allow-openai`
only after approval. `--semantic-themes` on `run` or `dream` also requires
authorization for the owner’s theme text.

## Disable, stop and roll back

For immediate isolation stop the single service with the **current** file
combination (`pc stop`, `pm stop`, or `pc -f compose.pilot-openai.yaml stop`).
Disable and disconnect the connector. Confirm exit 0 with the matching `ps -a`;
a forced shutdown is not a clean backup. Disconnect any model endpoint from
the project network and run `down` with that same file combination.

For a web-only restart set all of the following in the private env file;
leaving stale cue or provider switches can prevent startup:

```dotenv
PILOT_READER=off
PILOT_CAPTURE_SCOPE=off
PILOT_CAPTURE_MODE=human
PILOT_PROCESS=off
PILOT_SEMANTIC_THEMES=off
PILOT_SEMANTIC_RECALL=off
PILOT_CUE_OPENAI=no
PILOT_ALLOW_OPENAI=no
PILOT_DREAM_SECONDS=
```

Recreate using the **base file alone**. In each space stop capture, pause
processing and disable recall. These are distinct. Stopping a role does not
revoke persisted permissions, erase a queue or recall previously delivered
data. Revoke provider credentials separately if needed.

- For backup stop all access, close tunnels and verify clean exit before a
  cold backup of both mounts. Keep the matching build. See
  `docs/notebook-maintenance.md` (`maintenance.md` in the starter).
  Never delete WAL files, edit schema numbers or treat `down` as backup.
- Rehearse on disposable mounts with one invented receipt. Recreate, verify
  persistence, disable, restore and test revocation on the intended Unraid
  pool. Check modes, private sockets, no published ports and bridge membership.
- Roll back offline. Preserve the candidate pair. Switch back to the previous
  checkout, exact image, settings, plugin and matched original or restored
  config **and** data. Backups can resurrect old permissions or withdrawn data.
  Rotate keys, reconcile withdrawals and review pending work with web only.
  Test read-only before further opt-in. Newer changes are not replayed.
