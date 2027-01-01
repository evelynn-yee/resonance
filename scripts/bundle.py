"""Deterministic, standalone source bundles. Read tracked blobs, not local data."""
from hashlib import sha256
from io import BytesIO
import re
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from images import ROOT

COMMON = {
    "LICENSE", "LICENSE-CC-BY-SA-4.0", "LICENSING.md",
    "README.md", "RELEASE.md", "Dockerfile", "compose.yaml",
    ".dockerignore", "requirements.txt"}
SERVICE = {".env.example", ".gitignore", "PLAN.md", "compose.network.yaml"}
EXTRA = {
    "observatory": SERVICE | {
        "examples.jsonl", "observatory/index.html", "observatory/notebook.html",
        "observatory/fields.py", "observatory/memory_inference.py",
        "observatory/models.html", "observatory/static/model-plan.js",
        "tests/browser_cards.cjs", "tests/model_plan.cjs",
    },
    "distillery": SERVICE,
    "forge": {"env.example", "Dockerfile.training", "training.txt",
              "deploy/forge-worker.service", "deploy/forge-tray.desktop"},
}


def files(app):
    required = COMMON | EXTRA[app] | {app + "/__init__.py"}
    allowed = [rf"{app}/\w+\.py", rf"{app}/static/[\w.-]+\.(?:js|css|html)",
               r"tests/\w+\.(?:py|cjs|sh)"]
    if app == "observatory":
        allowed.append(r"observatory/\w[\w.-]*\.html")
    pattern = re.compile("|".join(allowed), re.ASCII)
    records = subprocess.check_output(
        ["git", "ls-files", "--stage", "-z", "--", "."], cwd=ROOT / "apps" / app
    )
    result = {}
    for row in records.decode().split("\0"):
        if not row:
            continue
        meta, name = row.split("\t", 1)
        if name not in required and not pattern.fullmatch(name):
            continue
        mode, oid, stage = meta.split()
        if mode not in {"100644", "100755"} or stage != "0":
            raise ValueError(f"Not a regular tracked file: {name}")
        data = subprocess.check_output(["git", "cat-file", "blob", oid], cwd=ROOT)
        result[name] = (int(mode, 8), data)
    if missing := required - result.keys():
        raise ValueError(f"Missing required files: {sorted(missing)}")
    return result


def bundle(app, version, image):
    return archive_bundle(app, version, image, files(app))


def archive_bundle(app, version, image, entries):
    overlay = f"services:\n  {app}:\n    image: {image}\n"
    entries["compose.registry.yaml"] = (0o100644, overlay.encode())
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for name, (mode, data) in sorted(entries.items()):
            info = ZipInfo(f"{app}/{name}")
            info.create_system = 3
            info.external_attr = mode << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    with ZipFile(stream) as archive:
        if archive.testzip() or archive.namelist() != [f"{app}/{n}" for n in sorted(entries)]:
            raise ValueError("Invalid archive")
        for name, (mode, data) in entries.items():
            item = archive.getinfo(f"{app}/{name}")
            if item.external_attr >> 16 != mode or archive.read(item) != data:
                raise ValueError(f"Bundle mismatch: {name}")
    name = f"{app}-{version}.zip"
    data = stream.getvalue()
    checksum = f"{sha256(data).hexdigest()}  {name}\n".encode()
    return {name: data, name + ".sha256": checksum}
