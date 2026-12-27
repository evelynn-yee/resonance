"""Validate a component tag and print its image plan. Never contacts Docker."""
import argparse
from pathlib import Path
import re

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
    notes = (folder / "RELEASE.md").read_text().splitlines()[0]
    if not re.search(r"(?<![0-9.])" + re.escape(version) + r"(?![0-9.])", notes):
        raise ValueError("Tag and release notes differ")
    return [(folder, dockerfile, f"{registry}/{owner}/{name}:{version}")
            for name, dockerfile in IMAGES[app]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("registry")
    parser.add_argument("owner")
    args = parser.parse_args()
    images = plan(args.tag, args.registry, args.owner.lower())
    for folder, dockerfile, image in images:
        print(f"{folder.name}/{dockerfile} -> {image}", flush=True)


if __name__ == "__main__":
    main()
