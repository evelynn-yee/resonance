import tempfile
import unittest
from pathlib import Path
import shutil
from observatory import llama
from observatory.processor import Processor
from observatory.storage import Store,Settings
from observatory.verify import verify


class ColdBackup(unittest.TestCase):
    def test_restore_to_empty_mounts(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, backup, dst = [Path(tmp)/name for name in ('source','backup','restore')]
            store=Store(src/'config',src/'data')
            store.start()
            store.update(Settings(instance_name='Cold restore marker'))
            token=store.run_check()
            proc=Processor(store)
            jobs=proc.run_examples()
            while proc.process_one():
                pass
            profile=llama.Profile(url='http://localhost:8080',model='demo')
            rev=llama.snapshot(store,profile)
            with store.connection() as db:
                db.execute("UPDATE runtime SET active=?",(rev,))
            verify(store)
            for name in ('config','data'):
                shutil.copytree(src/name,backup/name)
                shutil.copytree(backup/name,dst/name)
            restored=Store(dst/'config',dst/'data')
            verify(restored)
            restored.start()
            s=restored.status()
            self.assertEqual(s['instance_name'],'Cold restore marker')
            self.assertEqual(s['recent'][0]['token'],token)
            self.assertEqual(Processor(restored).job(jobs[0])['decision'],'KEEP')
            self.assertEqual(llama.load(restored,rev),profile)
            restored.run_check()
            self.assertEqual(restored.status()['checks'],2)
            self.assertEqual(store.status()['checks'],1)
            (dst/'config'/'profiles'/(rev+'.json')).write_text('{}')
            with self.assertRaises(ValueError):
                verify(restored)
