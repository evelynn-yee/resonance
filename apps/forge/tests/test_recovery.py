import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import gguf as g
import numpy as np
from safetensors.numpy import save_file

from forge import recovery as rec
from forge.protocol import RECOVERY_MODELS, Recovery
from forge.trainer import read, write
from forge.worker import cycle, registered
from tests import test_api


def fixture(home, profile=15, moe=False, quantize=None, experts=False):
    """Miniature synthetic projections. Optionally supply a real GGML quantizer."""
    model = RECOVERY_MODELS[-1 if moe else 0]
    rev = "1" * 40
    root = home / "models" / rev
    root.mkdir(exist_ok=True, parents=True)
    (root / "forge-revision").write_text(model + "@" + rev)
    config = {"model_type": "qwen3", "num_hidden_layers": 1, "hidden_size": 256}
    if moe:
        config["num_experts"] = 3
        config["layer_types"] = ["full_attention"]
        config = {"model_type": "qwen4_moe", "text_config": config}
    write(root / "config.json", config)
    names = rec.mapping(model, config, experts)
    path = home / (str(profile) + ".gguf")
    writer = g.GGUFWriter(str(path), "qwen4exp" if moe else "qwen3")
    writer.add_file_type(profile)
    writer.add_embedding_length(256)
    writer.add_block_count(1)
    writer.add_context_length(512)
    writer.add_head_count(4)
    writer.add_head_count_kv(4)
    writer.add_feed_forward_length(512)
    writer.add_layer_norm_rms_eps(1e-6)
    writer.add_rope_dimension_count(64)
    writer.add_tokenizer_model("llama")
    writer.add_token_list(
        ["<unk>", "<s>", "</s>"]
        + [f"<0x{i:02X}>" for i in range(256)]
        + ["▁", "a", "b", "c"]
    )
    writer.add_token_scores([0.0] * 263)
    writer.add_token_types([2, 3, 3] + [6] * 256 + [1] * 4)
    writer.add_bos_token_id(1)
    writer.add_eos_token_id(2)
    writer.add_unk_token_id(0)
    rng = np.random.default_rng(75)
    for n in (
        "output_norm",
        "blk.0.attn_norm",
        "blk.0.ffn_norm",
        "blk.0.attn_q_norm",
        "blk.0.attn_k_norm",
    ):
        writer.add_tensor(
            n + ".weight", np.ones(64 if "_q_" in n or "_k_" in n else 256, dtype="f")
        )
    for n in ("token_embd", "output"):
        writer.add_tensor(
            n + ".weight", rng.normal(0, 0.05, size=(263, 256)).astype("f")
        )
    weights = {}
    qt = g.GGMLQuantizationType
    for name, hf in names.items():
        typ = {15: qt.Q4_K, 12: qt.Q3_K, 11: qt.Q3_K, 10: qt.Q2_K, 19: qt.IQ2_XXS}[
            profile
        ]
        shape = (
            (256, 512)
            if "down" in name
            else (512, 256)
            if "ffn" in name
            else (256, 256)
        )
        if "_exps.weight" in name:
            shape = (shape[0] * 3, shape[1])
        if quantize:
            if "down" in name and profile in (15, 12):
                typ = qt.Q6_K if profile == 15 else qt.Q4_K
            weights[hf] = rng.normal(0, 0.04, size=shape).astype("f")
            data = quantize(weights[hf], typ)
        else:
            # Valid packed K blocks with controlled residual; no external runtime required.
            n, size = g.GGML_QUANT_SIZES[typ]
            blocks = rng.integers(
                0, 256, (shape[0] * shape[1] // n, size), dtype=np.uint8
            )
            if typ == qt.Q4_K:
                blocks[:, :4] = np.array([0.0001, 0.0004], np.float16).view("u1")
            elif typ == qt.Q2_K:
                blocks[:, -4:] = np.array([0.01, 0.004], np.float16).view("u1")
            elif typ == qt.Q3_K:
                blocks[:, -2:] = np.array([0.002], np.float16).view("u1")
            else:
                blocks[:, :2] = np.array([0.001], np.float16).view("u1")
            data = blocks.reshape(shape[0], -1)
            weights[hf] = g.dequantize(data, typ) + rng.normal(
                0, 0.002, size=shape
            ).astype("f")
        if "_exps.weight" in name:
            data = data.reshape(3, -1, data.shape[1])
            weights[name] = weights[hf].reshape(3, -1, shape[1])
            del weights[hf]
        writer.add_tensor(name, data, raw_dtype=typ)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()
    reference = dict(weights)
    if experts:
        prefix = "model.language_model.layers.0.mlp.experts."
        reference[prefix + "gate_up_proj"] = np.concatenate(
            [
                reference.pop("blk.0.ffn_" + key + "_exps.weight")
                for key in ("gate", "up")
            ],
            axis=1,
        )
        reference[prefix + "down_proj"] = reference.pop("blk.0.ffn_down_exps.weight")
    save_file(reference, root / "model.safetensors")
    rec.register(home, model, rev, path, experts)
    t = next(t for t in registered(home) if t["quant"] == rec.PROFILES[profile])
    return (
        Recovery(**t, name="test", rank=4 if experts else 16).model_dump(),
        path,
        weights,
    )


def verify(folder, path, weights):
    job = read(folder / "job.json")
    report = read(folder / "report.json")
    reader = g.GGUFReader(str(folder / "adapter.gguf"))
    assert reader.fields["adapter.lora.alpha"].contents() == job["rank"]
    assert reader.fields["general.type"].contents() == "adapter"
    assert reader.fields["adapter.type"].contents() == "lora"
    adapter = {t.name: t.data for t in reader.tensors}
    assert len(adapter) == job["matrices"] * 2
    names = rec.mapping(
        job["model"],
        read(folder.parent / "models" / job["revision"] / "config.json"),
        job["experts"],
    )
    before = after = 0
    for t in g.GGUFReader(str(path)).tensors:
        if t.name not in names:
            continue
        a, b = [adapter[t.name + ".lora_" + side].astype("f") for side in "ab"]
        diff = weights[
            t.name if "_exps.weight" in t.name else names[t.name]
        ] - g.dequantize(t.data, t.tensor_type)
        before += np.sum(diff**2, dtype=np.float64)
        after += np.sum((diff - b @ a) ** 2, dtype=np.float64)
    gain = 100 * (1 - (after / before) ** 0.5)
    assert 0 < gain <= 100 and abs(gain - report["residual_reduction_pct"]) < 0.002
    return gain


class TestRecovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.job = self.home / "run"
        self.job.mkdir()

    def test_profiles(self):
        for profile in rec.PROFILES:
            spec, path, weights = fixture(self.home, profile, moe=profile == 10)
            write(self.job / "job.json", spec)
            rec.run(self.job, self.home)
            verify(self.job, path, weights)

    def test_experts(self):
        spec, path, weights = fixture(self.home, moe=True, experts=True)
        with self.assertRaises(ValueError):
            Recovery.model_validate(spec | {"rank": 16})
        write(self.job / "job.json", spec)
        rec.run(self.job, self.home)
        verify(self.job, path, weights)
        self.assertEqual(spec["matrices"], 10)
        writer = g.GGUFReader(str(self.job / "adapter.gguf"))
        self.assertEqual(
            [
                x.data.shape
                for x in writer.tensors
                if "ffn_gate_exps.weight.lora_a" in x.name
            ],
            [(3, 4, 256)],
        )

    def test_wrong_revision(self):
        spec, path, weights = fixture(self.home)
        root = self.home / "models" / spec["revision"]
        save_file({k: -v for k, v in weights.items()}, root / "model.safetensors")
        rec.register(self.home, spec["model"], spec["revision"], path)
        target = next(
            t for t in registered(self.home) if t["fingerprint"] != spec["fingerprint"]
        )
        write(self.job / "job.json", spec | target)
        with self.assertRaisesRegex(ValueError, "Suspicious residual"):
            rec.run(self.job, self.home)
        self.assertFalse((self.job / "result.zip").exists())

    def test_restart(self):
        spec, path, weights = fixture(self.home)
        write(self.job / "job.json", spec)
        fit = rec.fit

        def stop(*args):
            result = fit(*args)
            write(self.job / "control.json", "hibernate")
            return result

        with (
            patch.object(rec, "fit", side_effect=stop),
            self.assertRaises(SystemExit) as e,
        ):
            rec.run(self.job, self.home)
        self.assertEqual(e.exception.code, 75)
        write(self.job / "control.json", "run")
        with patch.object(rec, "fit", wraps=fit) as count:
            rec.run(self.job, self.home)
            self.assertEqual(count.call_count, 6)
        verify(self.job, path, weights)
        with path.open("ab") as f:
            f.write(b"changed")
        with self.assertRaisesRegex(ValueError, "Model changed"):
            rec.run(self.job, self.home)

    # Keep both polling and execution independent of free space on the CI host.
    @patch("forge.worker.hardware", return_value={"disk_gb": 8, "ram_gb": 4})
    def test_queue(self, _hardware):
        api = test_api.Api()
        api.setUp()
        self.addCleanup(api.doCleanups)
        api.pair()
        spec, _, _ = fixture(self.home)
        self.assertEqual(api.a.post("/api/recover", json=spec).status_code, 409)
        cfg = {
            "mode": "available",
            "gpu": False,
            "docker": True,
            "qlora": False,
            "limit": 80,
        }
        write(self.home / "config.json", cfg)
        self.assertFalse(cycle(api.w, self.home, 0.1))
        for bad in [
            {"rank": 3},
            {"path": "/tmp"},
            {"quant": "NF4"},
            {"method": "qlora"},
        ]:
            self.assertEqual(
                api.a.post("/api/recover", json=spec | bad).status_code, 422
            )
        i = api.a.post("/api/recover", json=spec).json()["id"]
        self.assertEqual(api.w.post("/worker/poll", json=api.poll).json(), {})
        api.a.post("/api/withdraw/" + api.d)
        self.assertTrue(cycle(api.w, self.home, 0.1))
        result = api.a.get("/api/export/" + i)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(
            set(zipfile.ZipFile(io.BytesIO(result.content)).namelist()),
            {"adapter.gguf", "job.json", "report.json"},
        )
        self.assertEqual(api.a.post("/api/select/" + i).status_code, 409)
        self.assertFalse(api.state()["registry"])
