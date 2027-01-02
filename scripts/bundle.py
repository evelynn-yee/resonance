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
        "observatory/_pilot.py", "compose.pilot.yaml", "compose.pilot-model.yaml",
        "compose.pilot-openai.yaml", "deploy/setup.sh", "deploy/pilot.env.example",
        "deploy/set-model.sh", "deploy/unraid.md", "observatory/notebook.html", "observatory/incremental.py",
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


def guide(path):
    # Like the rest of the package, consume the index, never a local override.
    mode, oid, stage = subprocess.check_output(
        ['git', 'ls-files', '--stage', '--', path], cwd=ROOT, text=True).split('\t')[0].split()
    if mode != '100644' or stage != '0':
        raise ValueError('Expected regular tracked operator guide')
    return 0o100644, subprocess.check_output(['git', 'cat-file', 'blob', oid], cwd=ROOT)


def supervised(entries, image, revision, channel):
    """Render one complete install kit, including matching source and runbooks."""
    if not re.fullmatch(r'[0-9a-f]{64}', revision) or revision == '0' * 64:
        raise ValueError('Expected full Observatory build revision')
    if channel not in ('beta', 'stable', 'release') or not re.fullmatch(
            r'[a-z0-9][a-z0-9.-]*(?::[0-9]+)?/[a-z0-9][a-z0-9._-]*/observatory:[a-z0-9.-]+', image):
        raise ValueError('Invalid Observatory channel or image')
    tag = image.rsplit(':', 1)[1]
    if not (re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', tag) if channel == 'release'
            else tag == channel + '-' + revision):
        raise ValueError('Image does not match channel and revision')
    project = 'observatory-' + channel
    # Never suggest the source web app's password, mounts, ports or local build.
    del entries['.env.example'], entries['compose.network.yaml']
    entries['notebook.md'] = entries['README.md']
    entries['operator-guide.md'] = guide('docs/pilot-deployment.md')
    entries['maintenance.md'] = guide('docs/notebook-maintenance.md')
    for name, target in [('unraid.md', 'README.md'), ('setup.sh', 'setup.sh'),
                         ('set-model.sh', 'set-model.sh'), ('pilot.env.example', 'pilot.env.example')]:
        entries[target] = entries.pop('deploy/' + name)
    entries['compose.yaml'] = entries.pop('compose.pilot.yaml')

    def replace(name, old, new):
        mode, data = entries[name]
        if data.count(old.encode()) != 1:
            raise ValueError('Unexpected install template: ' + name)
        entries[name] = mode, data.replace(old.encode(), new.encode())

    replace('compose.yaml', 'name: observatory-pilot\n', 'name: ' + project + '\n')
    replace('compose.yaml', '    image: observatory:local-${PILOT_REVISION:?Set the full build commit}\n'
            '    pull_policy: never\n', '    image: ' + image + '\n')
    replace('pilot.env.example', 'PILOT_REVISION=\n', 'PILOT_REVISION=' + revision + '\n')
    replace('pilot.env.example', 'PILOT_ROOT=/mnt/cache/appdata/observatory-pilot-a',
            'PILOT_ROOT=/mnt/cache/' + project)
    replace('setup.sh', 'root="$pool/observatory-test-a"', 'root="$pool/' + project + '"')
    replace('setup.sh', 'PILOT_INSTANCE=unraid-test-a', 'PILOT_INSTANCE=' + project)
    mode, guide_text = entries['README.md']
    entries['README.md'] = mode, guide_text.replace(b'observatory-CHANNEL', project.encode())
    entries['REVISION'] = 0o100644, (revision + '\n').encode()


def bundle(app, version, image, revision=None):
    entries = files(app)
    if app == 'observatory':
        if revision is None:
            revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        supervised(entries, image, revision, 'release')
    return archive_bundle(app, version, image, entries)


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
