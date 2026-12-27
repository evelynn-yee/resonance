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
from zipfile import ZipFile

from bundle import bundle
from images import IMAGES, ROOT, plan

BASELINES = {"observatory/v0.5.0", "distillery/v0.7.0", "forge/v0.2.0"}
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


def prepare(app, images, assets, dest, revision, rehearsal):
    dest.mkdir(parents=True, exist_ok=False)
    for name, data in assets.items():
        (dest / name).write_bytes(data)
        print("Verified", name, len(data), "bytes", flush=True)
    ids = {}
    with tempfile.TemporaryDirectory() as tmp:
        with ZipFile(dest / next(iter(assets))) as archive:
            archive.extractall(tmp)
        for (_, dockerfile, ref), (name, _) in zip(images, IMAGES[app], strict=True):
            iid = Path(tmp) / (name + ".iid")
            subprocess.run(["docker", "build", "--iidfile", str(iid), "-f", dockerfile,
                            "--label", "org.opencontainers.image.revision=" + revision, "."],
                           cwd=Path(tmp) / app, check=True)
            image = iid.read_text().strip()
            check(re.fullmatch(DIGEST, image), "Missing Docker image ID")
            subprocess.run(["sh", str(ROOT / "scripts/rehearse"), name, image], check=True)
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


def release(api, tag, revision, notes, assets, push):
    details = {"tag_name": tag, "target_commitish": revision, "name": tag, "body": notes}
    draft = api.request("POST", "", {**details, "draft": True})
    check(draft.get("draft") is True, "Expected a draft release")
    path = "/" + str(int(draft["id"]))
    print("Created draft", draft["id"], flush=True)
    for name, payload in assets.items():
        item = api.request("POST", path + "/assets?name=" + name, asset=(name, payload))
        check(item["name"] == name and item["size"] == len(payload), "Upload mismatch")
    saved = api.request("GET", path)
    check(saved.get("draft") is True and
          sorted((a["name"], a["size"]) for a in saved["assets"]) ==
          sorted((n, len(b)) for n, b in assets.items()), "Incomplete draft")
    pins = push()
    details["body"] += "\n\n## Verified images\n\n" + "\n".join(f"- `{p}`" for p in pins)
    published = api.request("PATCH", path, {**details, "draft": False})
    check(published["draft"] is False and published["tag_name"] == tag, "Check release state")
    print("Published", tag)


def push_images(host, user, token, ids):
    pins = []
    with tempfile.TemporaryDirectory() as config:
        def docker(*args, **opts):
            return run("docker", "--config", config, *args, **opts)

        docker("login", host, "--username", user, "--password-stdin", input=token)
        for ref, image in ids.items():
            docker("tag", image, ref)
            check(docker("image", "inspect", "--format", "{{.Id}}", ref) == image,
                  "Image changed after smoke test")
            result = docker("push", ref)
            match = re.search(r"\bdigest: (" + DIGEST + r")\b", result)
            check(match, f"Missing push digest: {ref}")
            pin = ref.rsplit(":", 1)[0] + "@" + match[1]
            print("Pushed", pin, flush=True)
            pulled = docker("pull", ref)
            check("Digest: " + match[1] in pulled and
                  docker("image", "inspect", "--format", "{{.Id}}", ref) == image,
                  f"Registry verification failed: {ref}")
            pins.append(pin)
    return pins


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
    if not rehearsal:
        check(tag not in BASELINES, "Imported baselines are rehearsal-only")
        check(os.environ.get("TAG_REF") == "refs/tags/" + tag and
              git("rev-parse", "--verify", "refs/tags/" + tag + "^{commit}") == revision,
              "Wrong release ref")
        git("merge-base", "--is-ancestor", revision, "refs/remotes/origin/main")
    assets = bundle(app, version, images[0][2])
    if args.mode != "publish":
        prepare(app, images, assets, args.output, revision, rehearsal)
        return

    check(os.environ.get("PUBLISH_IMAGES") == "true" and user and token and job,
          "Publishing disabled or missing credentials")
    check(os.environ.get("SERVER_URL", "").rstrip("/") == "https://" + args.host,
          "Registry must be the HTTPS Gitea host")
    receipt = json.loads((args.output / "checked.json").read_text())
    ids = receipt["images"]
    check(receipt["revision"] == revision and list(ids) == [i[2] for i in images]
          and all(re.fullmatch(DIGEST, i) for i in ids.values()), "Incomplete build receipt")
    for name, data in assets.items():
        check((args.output / name).read_bytes() == data, "Bundle changed after checks")
    notes = (images[0][0] / "RELEASE.md").read_text().strip()
    release(Gitea(args.host, args.repo, job), tag, revision, notes, assets,
            lambda: push_images(args.host, user, token, ids))


if __name__ == "__main__":
    main()
