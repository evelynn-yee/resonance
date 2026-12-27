"""Promote published releases without rebuilding or overwriting version tags."""
from hashlib import sha256
import re

import registry
from images import IMAGES


def stable_releases(api, app):
    releases = {}
    page = 1
    while True:
        batch = api.request("GET", f"?page={page}&limit=50")
        if not batch:
            return releases
        for release in batch:
            match = re.fullmatch(app + r"/v([0-9]+\.[0-9]+\.[0-9]+)", release["tag_name"])
            if not match or release["draft"] or release["prerelease"]:
                continue
            number = tuple(map(int, match[1].split(".")))
            if number in releases:
                raise RuntimeError("Ambiguous stable release history")
            releases[number] = release["body"].partition("\n## Verified images\n")[2].splitlines()
        page += 1


def promote(api, tag, user, token, pins):
    """Require published pins and verify the entire component before the first PUT."""
    app, version = tag.split("/v")
    number = tuple(map(int, version.split(".")))
    history = stable_releases(api, app)
    if number not in history:
        raise RuntimeError(f"Not a published stable release: {tag}")
    aliases = []
    if number == max(v for v in history if v[:2] == number[:2]):
        aliases.append(version.rsplit(".", 1)[0])
    if number == max(history):
        aliases.append("latest")
    if not aliases:
        print("Superseded release; no floating tags to update:", tag)
        return

    owner = api.repo.split("/")[0].lower()
    sources = {}
    pending = []
    for image, _ in IMAGES[app]:
        name = f"{owner}/{image}"
        bearer = registry.authorize(api.host, name, user, token)
        data = registry.manifest_bytes(api.host, name, version, bearer)
        if not data:
            raise RuntimeError(f"Missing {name}:{version}")
        digest = "sha256:" + sha256(data).hexdigest()
        pin = f"{api.host}/{name}@{digest}"
        if pin not in pins or f"- `{pin}`" not in history[number]:
            raise RuntimeError(f"Release digest mismatch: {name}:{version}")
        sources[name] = bearer, data, digest
        for alias in aliases:
            old = registry.manifest(api.host, name, alias, bearer)
            if old and old != digest:
                previous = f"- `{api.host}/{name}@{old}`"
                if not any(v < number and (alias == "latest" or v[:2] == number[:2])
                           and previous in lines for v, lines in history.items()):
                    raise RuntimeError(f"Unrecognized floating tag: {name}:{alias}")
            pending.append((name, alias, old))

    # A registry has no multi-tag transaction. Serialize publishers externally.
    for name, alias, old in pending:
        bearer, data, digest = sources[name]
        if old != digest:
            if registry.manifest(api.host, name, alias, bearer) != old:
                raise RuntimeError(f"Concurrent change: {name}:{alias}")
            registry.put_alias(api.host, name, alias, bearer, data)
        if registry.manifest(api.host, name, alias, bearer) != digest:
            raise RuntimeError(f"Floating tag verification failed: {name}:{alias}")
        print("Verified", f"{name}:{alias}", digest, flush=True)
