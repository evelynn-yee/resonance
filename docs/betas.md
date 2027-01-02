# Branch images and ZIPs

Each protected branch has its own automatic publisher and pause switch. A successful run publishes
**only the selected components**. There is no deployment, Git tag, version bump
or Gitea release. `stable` means a build from `main`, not a numbered release or
a promise that an existing database can be upgraded.

| Branch | Actions switch | Moving image tag | Pinned image tag and ZIP version | Generic package |
| --- | --- | --- | --- | --- |
| `develop` | `PUBLISH_DEVELOP_IMAGES` | `:beta` | `beta-<commit>` | `resonance-<app>-beta` |
| `main` | `PUBLISH_MAIN_IMAGES` | `:latest` | `stable-<commit>` | `resonance-<app>-stable` |

`<app>` is `observatory`, `distillery` or `forge`. `<commit>` is the full
64-character commit ID. Forge publishes **both** `forge-controller` and
`forge-training`; the other images have the same names as their apps.
[Numbered releases](releases.md) have their own `PUBLISH_IMAGES` switch and
version/minor tags. They do not move `:latest`. An existing `:latest` consumer
can therefore pick up branch builds on its next pull. Pin it before enabling
main publication if that isn't wanted.

## Install a test build

Find the generic package under the organization's **Packages**, or use the
verified download URLs in a successful workflow log. For example, substitute
one selected app, its channel and commit below:

```sh
app=observatory
channel=beta                 # beta for develop, stable for main
revision='<full commit from a successful run>'
version=$channel-$revision
base=https://gitea.evelynn.dev/api/packages/binary-star-labs/generic/resonance-$app-$channel/$version
file=$app-$version.zip
curl -fSLO "$base/$file" && curl -fSLO "$base/$file.sha256" && sha256sum -c "$file.sha256"
```

Only proceed on a checksum match. Extract into a **new directory**. Verify
`BETA.txt` or `STABLE.txt` against the run. Keep the ZIP and matching pinned
images. Never reuse live mounts, credentials or worker homes for a test.

### Observatory

**Start with the included `README.md`.** This is the supervised notebook kit,
not the source web app. Use `setup.sh`, the pinned `pilot.env.example` and
`compose.yaml` as instructed. Use a **fresh, private root** for each install;
the examples separate `observatory-beta` and `observatory-stable`. No host
ports are published. The kit includes `operator-guide.md`, `maintenance.md`,
`set-model.sh` and optional model and OpenAI overlays. Leave those options
off unless separately authorized. Do not copy a web `.env` or change the
image or `PILOT_REVISION`. Retain the exact build and its matching
[same-build cold backup](notebook-maintenance.md) together. Never upgrade or
roll back a notebook by changing a tag.

### Distillery and Forge

Copy `.env.example` (`env.example` for Forge) to `.env`. Set a new owner
password and review mounts, ownership and ports. Create private directories
first. Samples use `/mnt/cache/appdata/<app>-<channel>/`, with loopback ports
18766 and 18767 for beta or 28766 and 28767 for stable, respectively. Beta
ports overlap browser tests. Use a separate Compose project, for example
from the extracted `distillery/` directory:

```sh
docker compose -p distillery-beta config -q
docker compose -p distillery-beta pull
docker compose -p distillery-beta up -d --no-build
```

Use the Forge worker from the **same ZIP** as the controller. It selects the
matching training image without changing the protocol version. For a CPU
rehearsal use a separate desktop install. Before probing, pairing or starting
the worker in each shell, set a fresh home, for example:

```sh
export FORGE_HOME="$HOME/.local/share/forge-beta"
```

Pair through a tunnel to that channel's controller. Don't start an existing
desktop service or use a local training tag. A rolling `:beta` or `:latest`
image alone does not update the worker, Compose files, storage or an already
running container. Prefer a new pinned ZIP and restore matching data and code
together, never by downgrading a database.

## Operator setup

The former `PUBLISH_BETAS` flag is not used by this workflow. New switches can
be prepared before merge without turning on the old web-only publisher.

1. Use the trusted, disposable [release runner and registry setup](releases.md#ci-and-publishing-prerequisites),
   including `REGISTRY_HOST`, `REGISTRY_PUBLIC_URL`, `REGISTRY_USER`, the
   package-write secret `REGISTRY_TOKEN` and optional `REGISTRY_INTERNAL_HOST`.
   No release token is needed. Confirm the organization intends **public**
   image and generic package downloads. Protect both branches against direct
   or force pushes. Review workflows, dependencies, scripts and Dockerfiles.
   Restrict secrets and the release runner to trusted code; a job condition
   alone is not a security boundary. Keep one eligible runner with capacity
   one: registry updates are not atomic across images. Public Gitea APIs must
   expose protected tips and published release history.
2. With the relevant switch unset or `false`, use **Branch images and ZIPs →
   Run workflow** (`beta.yml`). Select `develop` or `main`, one component or
   `all`, and `rehearse` (default). The job runs all CPU suites, builds from
   extracted ZIPs and tests images by ID, without publishing credentials.
   Observatory also uses Docker Compose for the supervised rehearsal. Forge
   checks ROCm imports, not GPU training.
3. After approval, set **only the intended branch's switch** to exactly
   `true`. This enables automatic publication on subsequent pushes to that
   branch. Changing a variable alone does not start a run. Dispatch `all` +
   `publish` on the selected branch to seed it, or choose a single component.
   Check image digests (four for `all`) and ZIP/checksum downloads. To pause,
   set that switch to `false` and check already-running jobs separately.

## Selection and failure handling

- Automatic runs diff the entire push (`before` to event SHA), counting both
  sides of moves. `apps/<app>/` selects that component. `scripts/pilot-ci`,
  `docs/pilot-deployment.md` and `docs/notebook-maintenance.md` select
  Observatory. `contracts/` and shared packaging inputs listed in `SHARED` in
  `scripts/beta.py` select all; unrelated docs select none. A new branch
  selects all. Invalid bases and non-fast-forwards fail closed. Pull requests
  do not trigger this workflow.
- The publisher checks the protected branch tip, pushes commit tags, pulls
  them back, verifies IDs and digests, uploads ZIPs with checksums, then checks
  public downloads byte-for-byte. It verifies all manifests and the tip again
  before moving the channel alias. An existing different `:latest` must match
  a verified pin in a published non-prerelease for that component or a
  `stable-<commit>` manifest whose image revision is an ancestor of this build.
  Unknown aliases block promotion; inspect their provenance before proceeding.
- A failed run can leave commit images or files. Retry the same tip to reuse
  existing images only after revision, pull and smoke checks. Existing files
  must match exactly. Never replace a commit tag or asset; use a new commit
  for changed contents. If superseded, manually publish affected components
  at the new tip: later pushes do not replay older diffs.
- Network failure during promotion can leave partial aliases. Keep using the
  previous verified pins and inspect the registry before retrying the pair.
  Retain commit tags and matching ZIPs for rollback. There is no automatic
  deletion, migration or worker activation.

Offline checks: `python3 scripts/test_beta.py` and `scripts/test`. Mocked
registry tests cannot confirm live permissions, runner behavior or Docker builds.
