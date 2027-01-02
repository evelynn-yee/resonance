# Releasing on Gitea

Use **one reviewed component tag** per numbered release. The [branch channels](betas.md)
publish affected images and ZIPs from `develop` (`beta`) and `main` (`latest`)
without Git tags or numbered releases. Keep the separate Actions variable
`PUBLISH_IMAGES=false` until the team has reviewed the workflow, checked the
runner and approved a first release.
The publisher refuses the old `observatory/v0.5.1` and imported baselines `observatory/v0.5.0`,
`distillery/v0.7.0` and `forge/v0.2.0`. Never reuse a published tag either.
Development builds still report the pilot versions; record the exact commit.

## Rehearse without publishing

On protected main, choose **Actions → Release rehearsal → Run workflow**.
Select observatory, distillery or forge. Forge builds **both** images; allow
space for ROCm. The job uses the registry host variable for Compose but no
publishing credentials. It runs the offline release tests and all app suites,
builds from a freshly extracted ZIP, and checks each image by ID without
external network access or published ports. For Observatory also require the packaged
supervisor rehearsal, including the isolated worker network and cold restore.
Look for HTTP 200 for each service;
the training check imports ROCm libraries, not a GPU training run.

The runner must be disposable: the bundle, images and Docker caches are local
to the job. No registry login, push, tag, Gitea draft or attachment is made
in rehearsal. Offline tests simulate publication and failure cases; they
cannot prove registry access or Gitea token permissions.

## Observatory release checks

**The schema 22 notebook is not in 0.5.1.** Record the exact commit and image
ID. Never republish 0.5.1 or rely on a floating tag. Use fresh empty mounts,
verify refusal of other schemas, then rehearse [cold backup, validation and
restore](notebook-maintenance.md) with the same build. Do not import histories
or carry over grants by hand.

`python3 scripts/test_release.py` checks the ZIP against the Git index, not
unstaged changes. Check the owner notebook, model setup page and static assets
independently of the packager. Check `.dockerignore` separately:
a file in the ZIP can still be missing from the image.

With `apps/observatory/.venv` available (or `OBSERVATORY_PYTHON` set to its
absolute interpreter path), the release tests check access to `/`,
`/notebook` and `/model-setup` from a freshly extracted ZIP, first anonymously
and then with synthetic owner credentials. They also request the pages' linked scripts and
styles as the owner. Without an app environment this check skips; confirm it
ran before release. CPU CI runs `scripts/bootstrap` first.

Run these optional gates when reviewing the corresponding feature. Record
passes, failures and skipped gates separately; CPU CI covers neither.

- **Browser:** with the Observatory venv active, Node, `playwright-core` and
  its matching Chromium available, run `TMPDIR=/tmp sh tests/browser.sh`
  from the extracted `observatory/` directory. Keep loopback port 18765 free.
  Use a disposable host and synthetic data only.
- **OpenClaw connector:** from the repository root, not the standalone ZIP,
  run `TEST_UNIFIED=1 OPENCLAW_ROOT=/path/to/openclaw scripts/test-openclaw`
  with invented inputs and the pinned SDK and Node versions in the [connector test guide](../plugins/openclaw-observatory/README.md#offline-tests).
  Use disposable state and loopback fixtures, never a live Gateway, real
  credentials or a provider.

## CI and publishing prerequisites

- Enable Actions and Packages. Use a disposable Linux x86-64 `testing`
  runner with SHA-256-capable Git, Node 20, Python 3.13 (python3, python3.13,
  venv, pip), outbound dependency access and disk for CPU PyTorch. For
  root-started jobs, provide
  `setpriv` and [checkout access for UID/GID 1000:1000](../CONTRIBUTING.md).
  Pinned checkout resolves via Gitea's configured actions source. Mirror that
  commit locally if required.
- Use a separate ephemeral `release` runner with the same tools, an
  isolated Docker daemon and a Debian trixie job image with root inside the job
  for installing docker-cli and docker-buildx. Never mount the host Docker
  socket. Restrict release infrastructure and secrets to trusted workflows;
  labels alone are not access control. Do not run untrusted PRs there.
- Protect main and restrict `observatory/v*`, `distillery/v*` and `forge/v*` to
  trusted maintainers. Review the commit and workflow **before** tagging.
  The publisher checks the local tag and requires an ancestor of origin/main.
- Actions variables: `REGISTRY_HOST` (lowercase host and optional port of the
  HTTPS Gitea server, without scheme or path), `REGISTRY_USER` (bot username)
  and `PUBLISH_IMAGES`. Store **only** the bot's package-write token as the
  secret `REGISTRY_TOKEN`. Organization package write spans all its packages.
  The job requests code read and releases write for the temporary Gitea job
  token. Check owner/repository token ceilings; no repository PAT is required
  by the workflow. A draft-creation failure stops before any registry push.

The tag workflow sets `GIT_DEFAULT_HASH=sha256` during checkout, before
Git initializes the working tree. Set the Actions variable
`REGISTRY_PUBLIC_URL` to the public HTTPS Gitea origin (no path), e.g.
`https://git.example.org` for `REGISTRY_HOST=git.example.org`. Both may
be inherited from the organization. The runner’s internal Gitea address
may differ. The workflow checks agreement before checkout and the publisher
checks again before sending credentials. This catches configuration mistakes,
not malicious edits to both variables; restrict who can change them.

## Optional bridge uploads

To avoid public proxy upload limits set `REGISTRY_INTERNAL_HOST` to the
same registry's private Docker bridge alias and port (e.g. `registry.lan:3000`).
Leave it unset for direct HTTPS. The name must resolve to private IPv4
addresses in the job and point to the same service in the isolated daemon.
If HTTP is necessary, allow only that host:port as an insecure registry on
the release DinD daemon, never on the host. The DNS check is a guard against
mistakes, not proof of identity. Only use a trusted isolated network: a
temporary bearer and layer data are exposed on HTTP. Prefer TLS if available.

The job exchanges the package secret at the public HTTPS Gitea /v2/token
endpoint, requesting pull/push for each image. It gives Docker the resulting
bearer via a temporary config, not the bot password. Only the push uses the
alternate alias. Manifest checks, pull-back, release links and Compose
overrides always use the public host. Test both routes with a private image
and a large layer before rollout. Do not assume the bearer is restricted
more narrowly than the bot's actual server-side permissions.

## Prepare a release

Update the app version, Compose image, visible version strings, worker and
protocol references together. Start the app's RELEASE.md with a heading that
includes the version; its contents will become public. Review the allowlist
in scripts/bundle.py for new runtime files. The monorepo workflow uses this
shared packager, not the original app-local package.py scripts.

Check the mapping offline with `python3 scripts/images.py APP/vX.Y.Z HOST OWNER`.
Run `python3 scripts/test_release.py` for the offline release tests or
`scripts/test` for these and the application suites. For a local rehearsal on
a clean disposable Docker checkout, use e.g.
`python3 scripts/release.py rehearse observatory git.example.org lab/resonance`.
Unlike `images.py`, the last argument must be `OWNER/REPOSITORY`. The default
output is `artifacts/release`; choose a **nonexistent** directory with
`--output PATH` for subsequent runs.

After approval, set `PUBLISH_IMAGES=true` and push the new protected tag.
Return it to `false` after the run, including on failure. The job
runs tests and prepares a standalone ZIP, SHA-256 file and tested image IDs.
It stages the two files on a draft, checks names and sizes, then pushes the
exact-version images. It pulls each tag back and compares the
registry digest and local image ID. Only then does it publish the release
with image digests and then update floating tags (below). Link new packages to the repository and verify visibility
in Gitea. Signing, rollout and GPU validation remain manual.

**Recovery:** release publication is not atomic. An error can leave a draft
or public images, including only one of the Forge pair. Stop and inspect
the draft, package digests and logs before retrying. Do not move tags,
overwrite an existing version or blindly rerun a failed publish. Prefer a
new reviewed patch version if a package may already have been consumed.

## Floating container tags

Serialize publishers for a component, including any recovery. After the
release becomes public, the same job copies each verified manifest over
HTTPS without rebuilding or transferring layers. It checks the published
digest, then reads back each alias. Both Forge images must match the
release before any alias is written. Drafts and prereleases are excluded.

- `X.Y.Z` stays fixed. Release ZIPs continue to select this exact version.
- `X.Y` tracks the highest stable patch in that line.
- `latest` belongs exclusively to the protected `main` channel. A numbered
  release cannot move it, including an old patch or a recovery run.

**Partial updates:** registry writes are not atomic across tags or images.
A failure after the “Published” log line means the release already exists.
Do not rerun publication or draft recovery. Compare every affected tag with
the published digest list. For alias-only repair, rerun `floating.promote`
with the same published tag and independently checked pins in a trusted
environment. Matching aliases are left alone; an unknown digest stops the
update for investigation. Verify each alias before rolling out Forge as a pair.

## Resume an interrupted release

Only use **Component release → Run workflow** on protected `main` after
reviewing the failed job, tag, draft and current registry state. Do not
rerun the old job. The tag must be an ancestor of main with an identical
app directory. Both original attachments and the original release notes
must be intact. Recovery does not create a release or replace attachments.

1. Ensure there are no concurrent publishers. Restrict manual dispatch and
   tag creation to trusted maintainers. Registry checks are not atomic locks.
2. Record the existing tag, numeric draft ID and **independently verified**
   manifest digests from the original job and public HTTPS registry. Supply
   `pins` as JSON keyed by image name, e.g. `{"forge-controller":"sha256:…"}`
   with all 64 hex digits. Use `{}` only when no images have been published.
3. Temporarily enable `PUBLISH_IMAGES` and dispatch once with those inputs.
   Missing images are built and tested. Pinned images must match the registry,
   carry the tagged revision label and pass smoke tests after pull-back.
   Unexpected tags, changed draft bytes or incorrect pins stop publication.
4. Restore `PUBLISH_IMAGES=false` even on failure. Verify the published ZIP,
   checksum and each public manifest independently. If interrupted, inspect
   the new state before deciding whether another recovery is safe.

## Install a published version

For new Observatory ZIPs, use the included `README.md` and pinned `compose.yaml`,
not the Distillery example or a source build. Use the instructions shipped with
each release. Published Observatory 0.5.1
does not include the notebook. Download both attachments together. For example:

```sh
sha256sum -c distillery-X.Y.Z.zip.sha256
unzip distillery-X.Y.Z.zip
cd distillery
# Follow README.md to configure .env and prepare storage before starting.
docker compose -f compose.yaml -f compose.registry.yaml up -d --no-build --pull always
```

The generated override points to the versioned registry image. Add a network
override last if the app requires one. Without the registry override the usual
source build still works. For Docker GPU training only, pull the published
Forge training image on the worker host and give it the local tag expected
by the matching worker:

```sh
docker pull HOST/OWNER/forge-training@sha256:DIGEST
docker tag HOST/OWNER/forge-training@sha256:DIGEST forge-training:X.Y.Z
```

Substitute the actual version, namespace and digest from the release.
Checksums detect corruption; they are not signatures.

### Opt in to updates

For the notebook, pin the reviewed build and keep its mounts separate. The
following rolling tags are for **Distillery or Forge**, not notebook recovery.
In a server-managed Compose file, omit `build:`, keep your existing service
configuration and use e.g. `image: HOST/OWNER/distillery:latest` or
`image: HOST/OWNER/distillery:0.7`. A tag change does not restart a running
container. Run `docker compose up -d --pull always --no-build` in that project
when ready, or have your deployment system run it on a schedule. Review
migrations and back up persistent data first. For reproducible deployments
use the release digest instead. Keep Forge's worker and controller compatible.

## Licensing checks before a tag

The root LICENSE, LICENSE-CC-BY-SA-4.0 and LICENSING.md are canonical.
Keep identical copies in each app so independent Docker build contexts and
standalone ZIPs include them. Run the release tests to check parity.
Images install them under /usr/share/doc/resonance/.

Review third-party notices and redistribution obligations for the actual
image layers. Provide matching Corresponding Source, including build scripts,
alongside each image with clear download directions. Verify access from a
recipient account. Check the source offer before deploying a modified service.
The app ZIP alone does not establish compliance for third-party layers.
