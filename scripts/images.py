"""Plan by default. Build/push a single application's images on a trusted tag."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
IMAGES = {
    "observatory": [("observatory", "Dockerfile")],
    "distillery": [("distillery", "Dockerfile")],
    "forge": [("forge-controller", "Dockerfile"), ("forge-training", "Dockerfile.training")],
}


def plan(tag, registry, owner):
    match = re.fullmatch(r"(observatory|distillery|forge)/v([0-9]+\.[0-9]+\.[0-9]+)", tag)
    if not match or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*(?::[0-9]+)?", registry):
        raise ValueError("Expected app/vX.Y.Z and a lowercase registry host[:port]")
    if not re.fullmatch(r"[a-z0-9]+(?:[._-][a-z0-9]+)*", owner):
        raise ValueError("Invalid registry owner")
    app, version = match.groups()
    folder = ROOT / "apps" / app
    primary = IMAGES[app][0][0]
    if not re.search(r"^\s*image:\s*" + re.escape(primary + ":" + version) + r"\s*$",
                     (folder / "compose.yaml").read_text(), re.M):
        raise ValueError("Tag and Compose image version differ")
    version_file, key = {
        "forge": ("forge/protocol.py", "VERSION"),
        "observatory": ("observatory/__init__.py", "VERSION"),
        "distillery": ("distillery/main.py", "version"),
    }[app]
    if not re.search(r"\b" + key + r"""\s*=\s*["']""" + re.escape(version) + r"""["']""",
                     (folder / version_file).read_text()):
        raise ValueError("Tag and source version differ")
    return [(folder, dockerfile, f"{registry}/{owner}/{name}:{version}")
            for name, dockerfile in IMAGES[app]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("registry")
    parser.add_argument("owner")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    images = plan(args.tag, args.registry, args.owner.lower())
    for folder, dockerfile, image in images:
        print(f"{folder.name}/{dockerfile} -> {image}", flush=True)
    if not args.publish:
        return
    user = os.environ.pop("REGISTRY_USER", "")
    token = os.environ.pop("REGISTRY_TOKEN", "")
    if not user or not token:
        parser.error("Missing registry credentials")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory() as config:
        def docker(*cmd, **kwargs):
            subprocess.run(["docker", "--config", config, *cmd], check=True, **kwargs)

        for folder, dockerfile, image in images:
            docker("build", "-f", dockerfile, "-t", image, "--label",
                   "org.opencontainers.image.revision=" + revision, ".", cwd=folder)
        docker("login", args.registry, "-u", user, "--password-stdin", input=token, text=True)
        for _, _, image in images:
            docker("push", image)


if __name__ == "__main__":
    main()
