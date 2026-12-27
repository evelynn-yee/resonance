from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import mkdtemp
files=[
    "LICENSE", "LICENSE-CC-BY-SA-4.0", "LICENSING.md",
    'README.md','RELEASE.md','PLAN.md','Dockerfile','compose.yaml','compose.network.yaml','.env.example','.dockerignore','.gitignore','requirements.txt','package.py']
for pattern in ['distillery/*.py','distillery/static/*.html','distillery/static/*.css','distillery/static/*.js','tests/*.py','tests/*.cjs','tests/*.sh']:
    files+=sorted(map(str,Path().glob(pattern)))
out=Path('exports/distillery-0.7.1.zip')
out.parent.mkdir(exist_ok=True)
with ZipFile(out,'w',ZIP_DEFLATED) as z:
    for file in files:z.write(file,'distillery/'+file)
with ZipFile(out) as z:
    assert z.testzip() is None
    dest=mkdtemp()
    z.extractall(dest)
    for f in files:assert Path(f).read_bytes()==(Path(dest)/'distillery'/f).read_bytes()
    print(Path(dest)/'distillery')
