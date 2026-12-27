"""CPU residual fitting. Only the local operator can register model files."""

import hashlib
import re
import sys
import time
import zipfile
from pathlib import Path

from .protocol import Recovery, Target, encode, ensure, sha
from .trainer import read, write

PROFILES = {15: "Q4_K_M", 12: "Q3_K_M", 11: "Q3_K_S", 10: "Q2_K", 19: "IQ2_XXS"}
SPLIT = re.compile(r"(.+)-(\d{5})-of-(\d{5})\.gguf")


def shards(first):
    match = SPLIT.fullmatch(first.name)
    if not match:
        return [first]
    prefix, part, count = match.groups()
    ensure(part == "00001" and 1 <= int(count) <= 128, "Supply first GGUF shard")
    return [
        first.with_name(f"{prefix}-{i:05d}-of-{count}.gguf")
        for i in range(1, int(count) + 1)
    ]


def mapping(model, config, experts=False):
    """Direct mappings plus the explicit Qwen4 gate/up split."""
    moe = model.endswith("35B-A3B")
    ensure(
        config["model_type"] == ("qwen4_moe" if moe else "qwen3"),
        "Unexpected HF architecture",
    )
    c = config["text_config"] if moe else config
    count = c["num_hidden_layers"]
    ensure(0 < count <= 128, "Invalid layer count")
    out = {}
    for i in range(count):
        hf = ("model.language_model" if moe else "model") + f".layers.{i}."
        gg = f"blk.{i}."
        if not moe or c["layer_types"][i] == "full_attention":
            for name, short in zip(
                ("q", "k", "v", "o"), ("q", "k", "v", "output"), strict=True
            ):
                out[gg + "attn_" + short + ".weight"] = (
                    hf + "self_attn." + name + "_proj.weight"
                )
        for name in ("up", "gate", "down"):
            out[gg + "ffn_" + name + ("_shexp" if moe else "") + ".weight"] = (
                hf + ("mlp.shared_expert." if moe else "mlp.") + name + "_proj.weight"
            )
        if moe and experts:
            for name in ("gate", "up", "down"):
                suffix = "down_proj" if name == "down" else "gate_up_proj"
                out[gg + "ffn_" + name + "_exps.weight"] = hf + "mlp.experts." + suffix
    return out


def reference(root, model, experts=False):
    config = read(root / "config.json")
    names = mapping(model, config, experts)
    index = read(root / "model.safetensors.index.json")
    files = {
        name: index["weight_map"][hf] if index else "model.safetensors"
        for name, hf in names.items()
    }
    ensure(
        all(re.fullmatch(r"[a-zA-Z0-9_-]+\.safetensors", f) for f in files.values()),
        "Invalid reference filenames",
    )
    return names, files, config


def checksum(path, check):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(8 << 20):
            h.update(chunk)
            check()
    return h.hexdigest()


def inspect(root, model, revision, first, check=lambda: None, experts=False):
    import gguf
    from safetensors import safe_open

    names, files, config = reference(root, model, experts)
    paths = shards(first)
    parts = [gguf.GGUFReader(str(f)) for f in paths]
    header = parts[0]
    arch = header.fields["general.architecture"].contents()
    expected = "qwen4exp" if model.endswith("35B-A3B") else "qwen3"
    ensure(arch == expected, "Wrong GGUF architecture")
    c = config.get("text_config", config)
    for key, attr in [
        ("block_count", "num_hidden_layers"),
        ("embedding_length", "hidden_size"),
    ]:
        value = header.fields[arch + "." + key].contents()
        ensure(
            value == c[attr]
            or (key == "block_count" and arch == "qwen4exp" and value == c[attr] + 1),
            "GGUF config mismatch",
        )
    profile = PROFILES.get(header.fields["general.file_type"].contents())
    ensure(profile, "Expected Q4_K_M, Q3_K_M, Q3_K_S, Q2_K or IQ2_XXS")
    tensors = {}
    for i, part in enumerate(parts):
        if len(parts) > 1 or "split.count" in part.fields:
            ensure(
                part.fields["split.count"].contents() == len(parts)
                and part.fields["split.no"].contents() == i,
                "Wrong GGUF shard set",
            )
        for t in part.tensors:
            ensure(t.name not in tensors, "Duplicate tensor")
            tensors[t.name] = t
    work = {}
    for name, hf in names.items():
        ensure(name in tensors, f"Missing projection {name}")
        t = tensors[name]
        if t.tensor_type.name in ("F32", "F16", "BF16"):
            continue
        ensure(
            t.tensor_type.name
            in {
                "Q2_K",
                "Q3_K",
                "Q4_K",
                "Q5_K",
                "Q6_K",
                "Q8_0",
                "Q4_0",
                "Q5_0",
                "IQ2_XXS",
                "IQ2_XS",
                "IQ3_XXS",
                "IQ3_S",
                "IQ4_XS",
                "IQ4_NL",
            },
            "Unsupported GGUF tensor encoding",
        )
        with safe_open(root / files[name], framework="pt", device="cpu") as sf:
            shape = sf.get_slice(hf).get_shape()
            expected_shape = list(map(int, reversed(t.shape)))
            if "_exps.weight" in name:
                ensure(
                    len(expected_shape) == 3
                    and expected_shape[0] == c["num_experts"] <= 256,
                    "Expert layout mismatch",
                )
                if hf.endswith("gate_up_proj"):
                    expected_shape[1] *= 2
            else:
                ensure(len(expected_shape) == 2, "Expected 2D weight")
            ensure(
                shape == expected_shape
                and max(shape) <= 32768
                and shape[-1] * shape[-2] <= 150_000_000,
                "Wrong projection shape",
            )
        work[name] = (t, root / files[name], hf)
    ensure(work, "No quantized projections")
    hashes = {
        "gguf": [checksum(f, check) for f in paths],
        "reference": {
            f: checksum(root / f, check) for f in sorted(set(files.values()))
        },
        "layout": sha(encode([names, files, config])),
    }
    target = Target(
        model=model,
        revision=revision,
        quant=profile,
        fingerprint=sha(encode(hashes)),
        matrices=len(work),
        experts=experts,
    )
    return target, arch, work, hashes


def register(home, model, revision, path, experts=False):
    root = home / "models" / revision
    ensure(
        (root / "forge-revision").read_text() == model + "@" + revision,
        "Missing pinned reference",
    )
    path = Path(path).resolve(strict=True)
    target, *_ = inspect(root, model, revision, path, experts=experts)
    folder = home / "targets"
    folder.mkdir(exist_ok=True)
    write(
        folder / (target.fingerprint + ".json"),
        {"target": target.model_dump(), "first": str(path)},
    )
    print(
        f"Registered {target.quant}: {target.matrices} candidate tensors · {target.fingerprint[:12]}"
    )


def fit(t, path, hf, rank, control=lambda: None):
    import math

    import torch
    from safetensors import safe_open

    with safe_open(path, framework="pt", device="cpu") as sf:
        if len(t.shape) == 2:
            return factor(t.name, t.tensor_type, t.data, sf.get_tensor(hf), rank)
        view = sf.get_slice(hf)
        pieces = []
        for i in range(int(t.shape[2])):
            control()
            weight = view[i, :, :]
            if hf.endswith("gate_up_proj"):
                weight = weight.chunk(2, dim=0)[int("_up_exps." in t.name)]
            pieces.append(
                factor(t.name + str(i), t.tensor_type, t.data[i], weight, rank)
            )
        return {
            "a": torch.stack([x["a"] for x in pieces]),
            "b": torch.stack([x["b"] for x in pieces]),
            "before": math.hypot(*(x["before"] for x in pieces)),
            "after": math.hypot(*(x["after"] for x in pieces)),
        }


def factor(name, kind, data, weight, rank):
    import gguf
    import torch

    ensure(
        weight.dtype in (torch.bfloat16, torch.float16, torch.float32),
        "Expected floating reference",
    )
    weight = weight.float()
    quant = torch.from_numpy(gguf.dequantize(data, kind))
    ensure(
        weight.shape == quant.shape and min(weight.shape) >= rank,
        "Shape or rank mismatch",
    )
    diff = weight - quant
    before = float(diff.norm())
    scale = float(weight.norm())
    ensure(
        scale > 0 and 0 < before < 0.6 * scale,
        "Suspicious residual: check revision and layout",
    )
    # Truncated randomized SVD of W_ref - dequant(W_target), not of the reference.
    torch.manual_seed(int(sha(name.encode())[:8], 16))
    u, s, v = torch.svd_lowrank(diff, q=min(rank + 8, min(diff.shape)), niter=3)
    root = s[:rank].sqrt()
    a = (root[:, None] * v[:, :rank].T).half().contiguous()
    b = (u[:, :rank] * root).half().contiguous()
    # Measure the actual rounded factors at alpha/rank = 1.
    diff.addmm_(b.float(), a.float(), alpha=-1)
    after = float(diff.norm())
    ensure(0 <= after < before, "No measured improvement")
    return {"a": a, "b": b, "before": before, "after": after}


def run(p, home):
    import gguf
    import torch
    from safetensors.torch import load_file, save_file

    torch.set_num_threads(2)
    job = Recovery.model_validate(read(p / "job.json"))
    record = read(home / "targets" / (job.fingerprint + ".json"))
    ensure(record["target"] == job.target(), "Target not registered")
    root = home / "models" / job.revision
    ensure(
        (root / "forge-revision").read_text() == job.model + "@" + job.revision,
        "Reference mismatch",
    )

    def control():
        while True:
            cmd = read(p / "control.json", "run")
            if cmd == "hibernate":
                raise SystemExit(75)
            if cmd == "checkpoint":
                (p / "saved").touch()
            else:
                (p / "saved").unlink(missing_ok=True)
            if cmd != "pause":
                (p / "paused").unlink(missing_ok=True)
                return
            (p / "paused").touch()
            time.sleep(0.2)

    write(p / "metrics.json", {"step": 0, "total": job.matrices, "verifying": 1})
    target, arch, work, hashes = inspect(
        root, job.model, job.revision, Path(record["first"]), control, job.experts
    )
    ensure(
        target.model_dump() == job.target(),
        "Model changed: register the exact pair again",
    )
    writer = gguf.GGUFWriter(str(p / "adapter.tmp"), arch)
    writer.add_type("adapter")
    writer.add_string("adapter.type", "lora")
    writer.add_float32("adapter.lora.alpha", float(job.rank))
    writer.add_string("forge.target", job.fingerprint)
    details = []
    before_sq = after_sq = 0.0
    signature = sha(encode(job.model_dump()))
    for i, (name, (t, path, hf)) in enumerate(work.items(), 1):
        control()
        dest = p / f"{signature}-{i}.safetensors"
        if not dest.exists():
            result = fit(t, path, hf, job.rank, control)
            factors = {k: result[k] for k in ("a", "b")}
            factors["errors"] = torch.tensor(
                [result["before"], result["after"]], dtype=torch.float64
            )
            tmp = p / "recover.tmp"
            save_file(factors, str(tmp))
            tmp.replace(dest)
        saved = load_file(str(dest))
        before, after = saved["errors"].tolist()
        ensure(0 <= after < before, "Invalid saved residual")
        for side in ("a", "b"):
            writer.add_tensor(name + ".lora_" + side, saved[side].numpy())
        before_sq += before**2
        after_sq += after**2
        details.append(
            {
                "name": name,
                "encoding": t.tensor_type.name,
                "before": before,
                "after": after,
            }
        )
        gain = 100 * (1 - (after_sq / before_sq) ** 0.5)
        write(
            p / "metrics.json",
            {
                "step": i,
                "total": len(work),
                "checkpoint": i,
                "residual_reduction_pct": gain,
                "verifying": 0,
            },
        )
    control()
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()
    (p / "adapter.tmp").replace(p / "adapter.gguf")
    write(
        p / "report.json",
        {
            "target": job.target(),
            "hashes": hashes,
            "rank": job.rank,
            "matrices": details,
            "residual_reduction_pct": gain,
            "adapter_sha256": checksum(p / "adapter.gguf", control),
            "scope": "Selected weight tensors only; not an accuracy or perplexity score.",
        },
    )
    with zipfile.ZipFile(p / "result.tmp", "w") as z:
        for f in ("job.json", "report.json", "adapter.gguf"):
            z.write(p / f, f)
    (p / "result.tmp").replace(p / "result.zip")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
