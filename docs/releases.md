# Releasing on Gitea

## Rehearse without publishing

With the workflow on protected main, choose **Actions → Release rehearsal →
Run workflow** on main. Start with observatory. No tag, registry credentials
or publishing switch is needed. The job verifies the SHA-256 checkout and
Docker, runs all suites, builds one local image and checks it without publishing
ports. Look for HTTP 200 for a service. The larger forge-training option tests
ROCm imports only, not GPU execution. The job removes the temporary image tag;
Docker build caches remain. Rehearsal does not test registry access.

## CI and publishing prerequisites

- Enable Gitea Actions and Packages. Use an isolated disposable Linux x86-64
  runner labelled `resonance-test` with Git, Node 20, Python 3.13 (python3,
  python3.13, venv and pip), outbound dependency access and enough disk for CPU
  PyTorch. The test workflow runs all suites on pushes to main.
- The pinned `actions/checkout` step resolves via Gitea's configured actions
  source. To avoid external action fetches, mirror that commit on the instance
  and use Gitea's self-hosted actions source or an absolute local action URL.
- Use a separate ephemeral `resonance-release` runner with the same tools,
  its own Docker daemon and space for ROCm. Use a Debian trixie job image with
  root inside the job for installing docker-cli and docker-buildx; never mount
  the host Docker socket. Isolate privileged builds from untrusted jobs:
  a runner label alone is not access control. Restrict release infrastructure
  and credentials to trusted workflows. Protect main and all component tag
  patterns; review the tagged commit before release. Do not expose credentials
  or a Docker socket to untrusted PRs.
- Set Actions variable `REGISTRY_HOST` to the lowercase Gitea registry host
  (optional port, no scheme or path). Use secrets `REGISTRY_USER` and
  `REGISTRY_TOKEN` for an account authorized to write packages in the repository
  owner's namespace. Enable `PUBLISH_IMAGES=true` only after a private rehearsal.
  Use a Gitea version supporting the contexts in the workflows.

## What a tag does

Update application version, Compose image, worker references and release notes
together. Check the mapping offline (no Docker, no credentials):

```sh
python3 scripts/images.py observatory/v0.5.0 git.example.org lab
python3 scripts/images.py distillery/v0.7.0 git.example.org lab
python3 scripts/images.py forge/v0.2.0 git.example.org lab
```

A matching protected tag push with publishing enabled validates the version,
tests all three apps and builds only the selected app. Forge produces both
`forge-controller` and `forge-training`. The workflow pushes versioned tags
under `HOST/owner/IMAGE:VERSION`, never `latest`. A failed second push can leave
a partial Forge release; verify both digests before announcing. Check package
visibility and link each package to the repository in Gitea after first push.

Release pages, ZIP attachments, signatures and deployment are manual. Don't tag
the imported pilots as new releases. To use a verified registry image with the
existing manifests, pull the exact image, tag it locally with the matching short
name and version, then use `docker compose up -d --no-build --pull never`.
The worker also expects a local `forge-training:VERSION` tag.
