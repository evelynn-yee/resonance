"""Prepare locally, then optionally publish on a trusted component tag."""
import argparse
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
from urllib.parse import quote
from zipfile import ZipFile

import floating
import registry

from bundle import bundle
from images import IMAGES, ROOT, plan

BASELINES = {"observatory/v0.5.0", "observatory/v0.5.1", "distillery/v0.7.0", "forge/v0.2.0"}
DIGEST = r"sha256:[0-9a-f]{64}"


def run(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs).strip()


def git(*args):
    return run("git", *args, cwd=ROOT)


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def current_tag(app):
    name = IMAGES[app][0][0]
    compose = (ROOT / "apps" / app / "compose.yaml").read_text()
    match = re.search(r"^\s*image:\s*" + re.escape(name) + r":([\d.]+)\s*$", compose, re.M)
    if not match:
        raise ValueError("Missing Compose version")
    return app + "/v" + match[1]


def supervisor_probe(revision, *args):
    check(re.fullmatch(r'[a-f0-9]{64}', revision) and not os.environ.get('DOCKER_CONTEXT'),
          'Expected full revision and isolated Docker endpoint')
    app = ROOT / 'apps/observatory'
    subprocess.run([str(app / '.venv/bin/python'), '-I', '-B',
                    str(app / 'deploy/runner_rehearsal.py'), revision, *args], cwd=ROOT, check=True)


def rehearse_supervisor(revision, image, folder):
    # Only a scratch tag: never run a mutable registry alias or replace someone else's build.
    local = 'observatory:local-' + revision
    check(not run('docker', 'image', 'ls', '-q', '--no-trunc', '--filter', 'reference=' + local),
          'Existing Observatory rehearsal tag')
    subprocess.run(['docker', 'tag', image, local], check=True)
    supervisor_probe(revision, image, str(folder / 'compose.yaml'))
    check(run('docker', 'image', 'inspect', '--format', '{{.Id}}', local) == image,
          'Rehearsal tag changed')
    # Keep this last reference on the disposable daemon until the next step
    # publishes the tested image by ID. Never push the local tag.


def prepare(app, images, assets, dest, revision, rehearsal, existing=None):
    dest.mkdir(parents=True, exist_ok=False)
    for name, data in assets.items():
        (dest / name).write_bytes(data)
        print("Verified", name, len(data), "bytes", flush=True)
    ids = {}
    with tempfile.TemporaryDirectory() as tmp:
        with ZipFile(dest / next(iter(assets))) as archive:
            archive.extractall(tmp)
        for (_, dockerfile, ref), (name, _) in zip(images, IMAGES[app], strict=True):
            if existing and ref in existing:
                continue
            iid = Path(tmp) / (name + ".iid")
            extra = []
            if app == 'observatory':
                check((Path(tmp) / app / 'REVISION').read_text() == revision + '\n',
                      'Observatory kit does not match the build')
                supervisor_probe(revision, '--preflight')
                extra = ['--build-arg', 'PILOT_REVISION=' + revision]
            subprocess.run(["docker", "build", "--iidfile", str(iid), "-f", dockerfile, *extra,
                            "--label", "org.opencontainers.image.revision=" + revision, "."],
                           cwd=Path(tmp) / app, check=True)
            image = iid.read_text().strip()
            check(re.fullmatch(DIGEST, image), "Missing Docker image ID")
            subprocess.run(["sh", str(ROOT / "scripts/rehearse"), name, image], check=True)
            if app == 'observatory':
                rehearse_supervisor(revision, image, Path(tmp) / app)
            ids[ref] = image
    if not rehearsal:
        (dest / "checked.json").write_text(json.dumps({"revision": revision, "images": ids}))
    return ids


class Gitea:
    """Only send the job token to the configured Gitea host; never follow redirects."""
    def __init__(self, host, repo, token):
        self.host, self.repo, self.token = host, repo, token

    def request(self, method, path, data=None, asset=None):
        headers = {"Authorization": "Bearer " + self.token}
        body = None
        if asset:
            name, payload = asset
            boundary = secrets.token_hex(24)
            headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
            body = (f'--{boundary}\r\nContent-Disposition: form-data; name="attachment"; '
                    f'filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode()
            body += payload + f"\r\n--{boundary}--\r\n".encode()
        elif data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode()
        conn = http.client.HTTPSConnection(self.host, timeout=60)
        try:
            conn.request(method, f"/api/v1/repos/{self.repo}/releases{path}", body, headers)
            resp = conn.getresponse()
            check(resp.status in (200, 201), f"Gitea {method} {path}: HTTP {resp.status}")
            return json.loads(resp.read())
        finally:
            conn.close()

    def download(self, tag, name):
        path = f"/{self.repo}/releases/download/{quote(tag, safe='')}/{name}"
        conn = http.client.HTTPSConnection(self.host, timeout=60)
        try:
            conn.request("GET", path, headers={"Authorization": "Bearer " + self.token})
            response = conn.getresponse()
            check(response.status == 200, f"Draft download failed: HTTP {response.status}")
            return response.read()
        finally:
            conn.close()


def release(api, tag, revision, notes, assets, push, draft_id=""):
    details = {"tag_name": tag, "target_commitish": revision, "name": tag, "body": notes}
    if draft_id:
        check(re.fullmatch("[1-9][0-9]*", draft_id), "Invalid draft ID")
        path = "/" + draft_id
    else:
        draft = api.request("POST", "", {**details, "draft": True})
        check(draft.get("draft") is True, "Expected a draft release")
        path = "/" + str(int(draft["id"]))
        print("Created draft", draft["id"], flush=True)
        for name, payload in assets.items():
            item = api.request("POST", path + "/assets?name=" + name, asset=(name, payload))
            check(item["name"] == name and item["size"] == len(payload), "Upload mismatch")

    def verify():
        saved = api.request("GET", path)
        check(saved.get("draft") is True and
              sorted((a["name"], a["size"]) for a in saved["assets"]) ==
              sorted((n, len(b)) for n, b in assets.items()), "Incomplete draft")
        if draft_id:
            check(str(saved["id"]) == draft_id and saved["tag_name"] == tag
                  and saved["target_commitish"] == revision and saved["body"] == notes,
                  "Draft metadata changed")
            for name, data in assets.items():
                check(api.download(tag, name) == data, "Draft attachment changed")

    verify()
    pins = push()
    if draft_id:
        verify()
    details["body"] += "\n\n## Verified images\n\n" + "\n".join(f"- `{p}`" for p in pins)
    published = api.request("PATCH", path, {**details, "draft": False})
    check(published["draft"] is False and published["tag_name"] == tag, "Check release state")
    print("Published", tag, flush=True)
    return pins


def push_images(host, user, token, ids, internal="", existing=None, revision=None):
    target = registry.route(host, internal)
    pins = []
    existing = existing or {}
    # Check the whole set before the first write; recheck each just before use.
    def verify_state(expected):
        for ref in ids:
            name, version = ref.split("/", 1)[1].split(":")
            bearer = registry.authorize(host, name, user, token)
            check(registry.manifest(host, name, version, bearer) == expected.get(ref),
                  f"Unexpected registry state: {ref}")

    verify_state(existing)
    verified = {}
    with tempfile.TemporaryDirectory() as config:
        def docker(*args):
            return run("docker", "--config", config, *args)

        for ref, image in ids.items():
            name, version = ref.split("/", 1)[1].split(":")
            bearer = registry.authorize(host, name, user, token)
            registry.configure(config, host, target, bearer)
            digest = registry.manifest(host, name, version, bearer)
            check(digest == existing.get(ref), f"Unexpected registry state: {ref}")
            if digest is None:
                local = f"{target}/{name}:{version}"
                docker("tag", image, local)
                check(docker("image", "inspect", "--format", "{{.Id}}", local) == image,
                      "Image changed after smoke test")
                result = docker("push", local)
                match = re.search(r"\bdigest: (" + DIGEST + r")\b", result)
                check(match, f"Missing push digest: {ref}")
                digest = match[1]
                print("Pushed", ref, digest, flush=True)
            else:
                print("Reusing", ref, digest, flush=True)

            # Always pull and verify via public HTTPS, not the upload alias.
            pulled = docker("pull", ref)
            actual = docker("image", "inspect", "--format", "{{.Id}}", ref)
            check("Digest: " + digest in pulled and
                  registry.manifest(host, name, version, bearer) == digest,
                  f"Registry verification failed: {ref}")
            if ref in existing:
                label = '{{index .Config.Labels "org.opencontainers.image.revision"}}'
                check(docker("image", "inspect", "--format", label, actual) == revision,
                      "Existing image revision mismatch")
                if name.split('/')[1] == 'observatory':
                    # Old development images can pass the HTTP check without
                    # containing the launcher. Check the pulled ID, not the tag.
                    embedded = docker('run', '--rm', '--pull=never', '--network=none', '--read-only',
                                      '--cap-drop=ALL', '--security-opt=no-new-privileges',
                                      '--entrypoint', 'python', actual, '-B', '-c',
                                      'from observatory import _pilot; print(open("/app/REVISION").read().strip())')
                    check(embedded == revision, 'Existing Observatory supervisor revision mismatch')
                subprocess.run(["sh", str(ROOT / "scripts/rehearse"), name.split("/")[1], actual],
                               check=True)
            else:
                check(actual == image, f"Registry verification failed: {ref}")
            verified[ref] = digest
            pins.append(ref.rsplit(":", 1)[0] + "@" + digest)
    verify_state(verified)
    return pins


def recovery(images, tag, head, draft_id, pins):
    check(os.environ.get("TAG_REF") == "refs/heads/main" and
          git("rev-parse", "refs/remotes/origin/main") == head, "Recover from current main only")
    check(re.fullmatch("[1-9][0-9]*", draft_id), "Expected draft ID")
    revision = git("rev-parse", "--verify", "refs/tags/" + tag + "^{commit}")
    git("merge-base", "--is-ancestor", revision, head)
    inputs = ["apps/" + tag.split("/")[0]]
    if tag.startswith('observatory/'):
        inputs.extend(['docs/pilot-deployment.md', 'docs/notebook-maintenance.md'])
    git("diff", "--exit-code", "--quiet", revision, head, "--", *inputs)
    expected = json.loads(pins)
    refs = {ref.split("/")[-1].split(":")[0]: ref for _, _, ref in images}
    check(isinstance(expected, dict) and expected.keys() <= refs.keys() and
          all(isinstance(d, str) and re.fullmatch(DIGEST, d) for d in expected.values()),
          "Expected image names and sha256 digests")
    return revision, {refs[name]: digest for name, digest in expected.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["rehearse", "prepare", "publish"])
    parser.add_argument("target", help="component for rehearsal, app/vX.Y.Z otherwise")
    parser.add_argument("host")
    parser.add_argument("repo")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "release")
    args = parser.parse_args()
    user = os.environ.pop("REGISTRY_USER", "")
    token = os.environ.pop("REGISTRY_TOKEN", "")
    job = os.environ.pop("RELEASE_JOB_TOKEN", "")
    rehearsal = args.mode == "rehearse"
    if rehearsal and args.target not in IMAGES:
        parser.error("Unknown component")
    tag = current_tag(args.target) if rehearsal else args.target
    check(re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo, re.ASCII), "Invalid repository")
    images = plan(tag, args.host, args.repo.split("/")[0].lower())
    app, version = tag.split("/v")
    revision = git("rev-parse", "--verify", "HEAD")
    check(not git("status", "--porcelain", "--untracked-files=no"), "Use a clean checkout")
    existing = {}
    draft_id = ""
    if not rehearsal:
        check(tag not in BASELINES, "Already released or imported version: rehearsal only")
    if not rehearsal and os.environ.get("RELEASE_EVENT") == "workflow_dispatch":
        draft_id = os.environ.get("DRAFT_ID", "")
        revision, existing = recovery(images, tag, revision, draft_id, os.environ.get("PINS", ""))
    elif not rehearsal:
        check(os.environ.get("TAG_REF") == "refs/tags/" + tag and
              git("rev-parse", "--verify", "refs/tags/" + tag + "^{commit}") == revision,
              "Wrong release ref")
        git("merge-base", "--is-ancestor", revision, "refs/remotes/origin/main")
    assets = bundle(app, version, images[0][2], revision)
    if args.mode != "publish":
        prepare(app, images, assets, args.output, revision, rehearsal, existing)
        return

    check(os.environ.get("PUBLISH_IMAGES") == "true" and user and token and job,
          "Publishing disabled or missing credentials")
    check(os.environ.get("SERVER_URL", "").rstrip("/") == "https://" + args.host,
          "Registry must be the HTTPS Gitea host")
    receipt = json.loads((args.output / "checked.json").read_text())
    ids = receipt["images"]
    check(receipt["revision"] == revision and list(ids) == [i[2] for i in images if i[2] not in existing]
          and all(re.fullmatch(DIGEST, i) for i in ids.values()), "Incomplete build receipt")
    for name, data in assets.items():
        check((args.output / name).read_bytes() == data, "Bundle changed after checks")
    notes = (images[0][0] / "RELEASE.md").read_text().strip()
    ordered = {ref: ids.get(ref) for _, _, ref in images}
    api = Gitea(args.host, args.repo, job)
    internal = os.environ.get("REGISTRY_INTERNAL_HOST", "")
    pins = release(api, tag, revision, notes, assets,
                   lambda: push_images(args.host, user, token, ordered, internal, existing, revision),
                   draft_id)
    floating.promote(api, tag, user, token, pins)


if __name__ == "__main__":
    main()
