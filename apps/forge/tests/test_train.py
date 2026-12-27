import tempfile
import unittest
import zipfile
from pathlib import Path

from forge.protocol import Job, fixture, inspect_bundle
from forge.trainer import read, run, tokenize, write


class Training(unittest.TestCase):
    def test_mask(self):
        m = [{"content": "abc"}, {"content": "xyz"}]
        _x, y = tokenize(None, m, 100)
        self.assertEqual(y, [-100] * 5 + [120, 121, 122, 2])
        with self.assertRaises(ValueError):
            tokenize(None, m, 6)

    def test_train(self):
        import torch
        from safetensors.torch import load_file

        with tempfile.TemporaryDirectory() as tmp:
            data, items = inspect_bundle(fixture())
            p = Path(tmp)
            for k, b in items.items():
                (p / k).write_bytes(b)
            write(
                p / "job.json",
                Job(
                    name="CPU", data=data["id"], accumulation=1, every=1, keep=2
                ).model_dump(),
            )
            write(p / "control.json", "hibernate")
            with self.assertRaises(SystemExit) as e:
                run(p, p)
            self.assertEqual(e.exception.code, 75)
            write(p / "control.json", "run")
            run(p, p)

            def weights():
                return load_file(p / "adapter/adapter_model.safetensors")

            out = weights()
            self.assertTrue(
                any(v.abs().sum() > 0 for k, v in out.items() if "lora_B" in k)
            )
            self.assertEqual(len(list(p.glob("step-*.pt"))), 2)
            self.assertEqual(read(p / "metrics.json")["step"], 4)
            self.assertIsNone(zipfile.ZipFile(p / "result.zip").testzip())
            (p / "step-0000004.pt").unlink()
            run(p, p)
            self.assertTrue(all(torch.equal(v, out[k]) for k, v in weights().items()))
