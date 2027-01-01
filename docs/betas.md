# Testing development betas

Beta builds are public test artifacts of **protected `development`**, not
stable releases. No `main` merge, version bump, Git tag or release draft is
needed. The channel has its own switch, `PUBLISH_BETAS`. It does not require
`PUBLISH_IMAGES` and never promotes `latest`, minor or numbered tags.

## Install a test build

Look under the organization's **Packages** for `resonance-observatory-beta`,
`resonance-distillery-beta` or `resonance-forge-beta`. Pick one version,
`beta-<full 64-character commit>`. The workflow logs the verified download URLs.
For example, after substituting the commit from the successful run:

```sh
app=observatory
revision='<full development commit>'
version=beta-$revision
base=https://gitea.evelynn.dev/api/packages/binary-star-labs/generic/resonance-$app-beta/$version
file=$app-$version.zip
curl -fSLO "$base/$file" && curl -fSLO "$base/$file.sha256" && sha256sum -c "$file.sha256"
```

Only proceed on a checksum match. Extract into a **new directory** and read
`BETA.txt`. Use the supplied `compose.yaml` instead of building locally.
Copy `.env.example` (`env.example` for Forge) to `.env`, set a new owner password,
and review all mounts, ownership and ports. The beta sample suggests separate
`/mnt/cache/appdata/<app>-beta/` paths and loopback ports 18765–18767. Create
fresh directories first; choose suitable private paths for your host. Do not
reuse stable mounts, secrets, worker homes or operational data. Use a separate
Compose project, for example from the extracted `observatory/` directory:

```sh
docker compose -p observatory-beta config -q
docker compose -p observatory-beta pull
docker compose -p observatory-beta up -d --no-build
```

The ZIP pins `observatory`, `distillery` or `forge-controller` to its exact
`beta-<commit>` image. The Forge worker from that ZIP also selects the matching
`forge-training` image without changing the protocol version. Keep the pair
together. Use an isolated `FORGE_HOME`; no worker is paired automatically.
Use `:beta` instead for an explicitly rolling test install, pulling again to
update. A tag update does **not** restart a running container. Prefer the ZIP
when services, worker code or storage formats change. The application version
alone may still match a stable pilot. Roll back using the previous ZIP and
matching cold snapshot or a fresh data directory, never by downgrading a database.

## Operator setup

1. Use the trusted, disposable [release runner and registry setup](releases.md#ci-and-publishing-prerequisites),
   including `REGISTRY_HOST`, `REGISTRY_PUBLIC_URL`, `REGISTRY_USER`, the
   package-write secret `REGISTRY_TOKEN` and optional `REGISTRY_INTERNAL_HOST`.
   No release token is needed. Confirm the organization intends **public**
   image and generic package downloads. Keep one serialized publisher: use a
   single eligible release runner with capacity one. Registry updates are not
   atomic across images. Restrict access to the runner and secrets, protect
   `development` against direct or force pushes and review every change to
   workflows, build scripts, dependencies and Dockerfiles. A job condition
   alone is not a security boundary. The public branch API must return the
   protected tip. Never enable the switch on an untrusted branch or fork.
2. Land the workflow on `development` with `PUBLISH_BETAS` unset or `false`.
   **Development betas → Run workflow**: choose `development`, a component
   or `all`, and `rehearse` (default). This runs all CPU suites, builds each
   selected image from its extracted ZIP and smoke-tests it by ID, with no
   publishing credentials. Forge includes ROCm imports, not GPU training.
   If the UI lists default-branch workflows only, dispatch the workflow by
   filename via Gitea's Actions API against `development` where supported.
3. After successful rehearsal and approval, set the repository Actions variable
   `PUBLISH_BETAS` to exactly `true`. This enables **automatic publication on
   subsequent pushes to `development`**. Changing the variable alone does not
   trigger a build. Dispatch `all` + `publish` once to seed all packages, or
   select one component to publish it independently. Check the four image
   digests and ZIP/checksum downloads. To pause, set the variable to `false`
   and check for already-running jobs separately. Leave stable switches alone.

## Selection and failure handling

- Automatic runs diff the entire push (`before` to event SHA), counting both
  sides of moves. Changes under `apps/<app>/` rebuild that component. Shared
  packaging, workflow, contract and license inputs select all; unrelated docs
  select none. A new branch selects all. Invalid bases or non-fast-forwards
  fail closed. Manual runs select exactly the requested component or all.
- All selected images must pass before the publisher runs. It verifies the
  protected tip, pushes commit tags, pulls them back, checks image IDs and
  digests, uploads the ZIPs with checksums, and checks anonymous downloads
  byte-for-byte. It checks every manifest and the tip again before moving
  `:beta`. It never writes a stable alias or a Git release.
- A failed run can leave commit images or files. Retry the same tip to reuse
  existing commit images only after revision, pull and smoke checks. An existing
  file must match exactly. Do not replace a commit tag or asset; make a new
  commit for changed contents. A manual rebuild of an already published commit
  does not replace its image. If newer pushes supersede a build or an earlier
  build failed, manually publish affected components at the new tip; later
  pushes do not replay older diffs.
- A network failure during alias updates can leave a partial set. Keep using
  the previous verified pins; inspect the registry before retrying the pair.
  Retain commit tags and matching ZIPs needed for rollback. There is no
  automatic deletion, deployment, data migration or worker activation.

Offline checks: `python3 scripts/test_beta.py` and `scripts/test`. Mocked
registry tests cannot confirm live permissions, runner behavior or Docker builds.
