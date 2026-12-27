import hashlib
import zipfile
from pathlib import Path

from forge.protocol import VERSION

files = [
    "LICENSE", "LICENSE-CC-BY-SA-4.0", "LICENSING.md",
    "README.md",
    "RELEASE.md",
    "Dockerfile",
    "Dockerfile.training",
    "compose.yaml",
    "env.example",
    ".dockerignore",
    "requirements.txt",
    "training.txt",
    "package.py",
]
for glob in [
    "forge/*.py",
    "forge/static/*.js",
    "forge/static/*.css",
    "forge/static/*.html",
    "tests/*.py",
    "tests/*.cjs",
    "tests/*.sh",
    "deploy/*.service",
    "deploy/*.desktop",
]:
    files.extend(sorted(str(f) for f in Path(".").glob(glob)))
out = Path("exports") / f"forge-{VERSION}.zip"
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, "w") as z:
    for f in files:
        assert not Path(f).is_symlink()
        z.writestr(
            zipfile.ZipInfo("forge/" + f),
            Path(f).read_bytes(),
            compress_type=zipfile.ZIP_DEFLATED,
        )
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
    for f in files:
        assert z.read("forge/" + f) == Path(f).read_bytes()
digest = hashlib.sha256(out.read_bytes()).hexdigest()
out.with_suffix(".zip.sha256").write_text(digest + "  " + out.name + "\n")
print(len(files), digest)
