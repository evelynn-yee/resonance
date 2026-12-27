# Releasing on Gitea

Use **one reviewed component tag** per release. A merge to main runs tests;
it never publishes. Keep the Actions variable `PUBLISH_IMAGES=false` until the
team has reviewed the workflow, checked the runner and approved a first release.
Never tag the three imported pilot versions: the publisher refuses them.

## Rehearse without publishing

On protected main, choose **Actions → Release rehearsal → Run workflow**.
Select observatory, distillery or forge. Forge builds **both** images; allow
space for ROCm. The job uses the registry host variable for Compose but no
publishing credentials. It runs the offline release tests and all app suites,
builds from a freshly extracted ZIP, and checks each image by ID without
network access or published ports. Look for HTTP 200 for each service;
the training check imports ROCm libraries, not a GPU training run.

The runner must be disposable: the bundle, images and Docker caches are local
to the job. No registry login, push, tag, Gitea draft or attachment is made
in rehearsal. Offline tests simulate publication and failure cases; they
cannot prove registry access or Gitea token permissions.

## CI and publishing prerequisites

- Enable Actions and Packages. Use a disposable Linux x86-64 `resonance-test`
  runner with Git, Node 20, Python 3.13 (python3, python3.13, venv, pip), outbound
  dependency access and disk for CPU PyTorch. Pinned checkout resolves via
  Gitea's configured actions source. Mirror that commit locally if required.
- Use a separate ephemeral `resonance-release` runner with the same tools, an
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
`python3 scripts/release.py rehearse observatory git.example.org lab`.
Use a fresh directory with `--output PATH` for subsequent runs.

After approval, enable publishing and push the new protected tag. The job
runs tests and prepares a standalone ZIP, SHA-256 file and tested image IDs.
It stages the two files on a draft, checks names and sizes, then pushes the
versioned images (never latest). It pulls each tag back and compares the
registry digest and local image ID. Only then does it publish the release
with image digests. Link new packages to the repository and verify visibility
in Gitea. Signing, rollout and GPU validation remain manual.

**Recovery:** release publication is not atomic. An error can leave a draft
or public images, including only one of the Forge pair. Stop and inspect
the draft, package digests and logs before retrying. Do not move tags,
overwrite an existing version or blindly rerun a failed publish. Prefer a
new reviewed patch version if a package may already have been consumed.

## Install a published version

Download both attachments together. From that directory, for example:

```sh
sha256sum -c observatory-X.Y.Z.zip.sha256
unzip observatory-X.Y.Z.zip
cd observatory
# Follow README.md to configure .env and prepare storage before starting.
docker compose -f compose.yaml -f compose.registry.yaml up -d --no-build --pull always
```

The generated override points to the versioned registry image. Add the
network override last if required. Without the registry override the usual
source build still works. On the Forge worker host, pull the published
training digest and give it the local tag expected by the worker:

```sh
docker pull HOST/OWNER/forge-training@sha256:DIGEST
docker tag HOST/OWNER/forge-training@sha256:DIGEST forge-training:X.Y.Z
```

Substitute the actual version, namespace and digest from the release.
Checksums detect corruption; they are not signatures.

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
