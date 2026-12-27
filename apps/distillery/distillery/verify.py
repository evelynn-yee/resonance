"""Read-only integrity checks for a stopped, restored installation."""
import os, json, sqlite3, hashlib
from contextlib import closing
from pathlib import Path

def verify(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        if db.execute('pragma integrity_check').fetchone()!=('ok',):raise ValueError('integrity')
        if db.execute('pragma user_version').fetchone()!=(1,):raise ValueError('schema')
        records={(k,i):json.loads(body) for k,i,body in db.execute('select kind,id,body from objects')}
        for (k,i),x in records.items():
            if x['id']!=i:raise ValueError('record id mismatch')
            if k=='source' and not x['withdrawn']:
                row=db.execute('select bytes from originals where id=?',(i,)).fetchone()
                if not row or hashlib.sha256(row[0]).hexdigest()!=x['sha256']:raise ValueError('missing or damaged original')
            if k=='job':records['profile',x['rev']]
            if k=='unit':records['source',x['source']]
            if k=='example':records['job',x['parent']]
            if k=='setting':
                for rev in x['active'].values():records['profile',rev]
            for ref in x.get('units',[]):records['unit',ref]
        return len(records)
if __name__=='__main__':
    print('Records checked:',verify(Path(os.getenv('DATA_DIR','/data'))/'distillery.db'))
