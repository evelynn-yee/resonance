"""One job per process. No controller credentials, network or arbitrary model code."""

import importlib.metadata
import json
import math
import os
import random
import subprocess
import sys
import time
import zipfile
from contextlib import nullcontext
from pathlib import Path

from .protocol import FILES, Job, encode, ensure, rows, sha


def write(p, v):
    tmp = p.with_suffix(".writing")
    tmp.write_bytes(encode(v))
    tmp.replace(p)


def read(p, default=None):
    try:
        return json.loads(p.read_bytes())
    except FileNotFoundError:
        return default


def tokenize(tok, m, limit):
    if tok is None:
        prefix = [1, *m[0]["content"].encode(), 3]
        full = prefix + list(m[1]["content"].encode()) + [2]
    else:

        def render(msg, gen):
            return tok.apply_chat_template(
                msg, tokenize=False, add_generation_prompt=gen, enable_thinking=False
            )

        prefix = tok.encode(render(m[:1], True), add_special_tokens=False)
        full = tok.encode(render(m, False), add_special_tokens=False)
        ensure(full[: len(prefix)] == prefix, "Chat template not prefix-aligned")
        target = tok.decode(full[len(prefix) :], skip_special_tokens=True).strip()
        ensure(target == m[1]["content"].strip(), "Assistant-only mask mismatch")
    ensure(
        0 < len(prefix) < len(full) <= limit,
        "Example too long or empty; no silent clipping",
    )
    return full, [-100] * len(prefix) + full[len(prefix) :]


def run(p, cache):
    import torch
    from peft import (
        LoraConfig,
        get_peft_model,
        get_peft_model_state_dict,
        prepare_model_for_kbit_training,
        set_peft_model_state_dict,
    )
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        Qwen3Config,
        Qwen3ForCausalLM,
    )

    q = Job.model_validate(read(p / "job.json"))
    tiny = q.model == "tiny"
    torch.manual_seed(q.seed)
    torch.set_num_threads(1)
    device = "cpu" if tiny else "cuda"
    source = cache / q.revision
    tok = None
    metrics = {}

    def emit(**kw):
        metrics.update(kw)
        write(p / "metrics.json", metrics)

    emit(step=0)
    train, valid = [rows((p / k).read_bytes()) for k in FILES]
    ensure(train and valid, "Empty split")
    if tiny:
        base = Qwen3ForCausalLM(
            Qwen3Config(
                vocab_size=260,
                hidden_size=32,
                intermediate_size=64,
                num_hidden_layers=2,
                num_attention_heads=4,
                num_key_value_heads=2,
                head_dim=8,
                max_position_embeddings=4096,
                bos_token_id=1,
                eos_token_id=2,
                pad_token_id=0,
            )
        )
    else:
        ensure(
            torch.version.hip
            and torch.cuda.is_available()
            and torch.cuda.is_bf16_supported(),
            "ROCm BF16 unavailable",
        )
        ensure(
            (source / "forge-revision").read_text() == q.model + "@" + q.revision,
            "Model cache mismatch",
        )
        tok = AutoTokenizer.from_pretrained(
            source, local_files_only=True, trust_remote_code=False
        )
        args = {
            "local_files_only": True,
            "trust_remote_code": False,
            "use_safetensors": True,
            "dtype": torch.bfloat16,
            "device_map": {"": 0},
        }
        if q.method == "qlora":
            args["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,
                bnb_4bit_compute_dtype=torch.bfloat16,
            )
        base = AutoModelForCausalLM.from_pretrained(source, **args)
        if q.method == "qlora":
            base = prepare_model_for_kbit_training(
                base, use_gradient_checkpointing=False
            )
        base.gradient_checkpointing_enable(
            gradient_checkpointing_kwargs={"use_reentrant": False}
        )
    base.config.use_cache = False
    model = get_peft_model(
        base,
        LoraConfig(
            r=q.rank,
            lora_alpha=q.alpha,
            lora_dropout=q.dropout,
            target_modules="all-linear",
            task_type="CAUSAL_LM",
        ),
    )
    params = [v for k, v in model.named_parameters() if v.requires_grad]
    ensure(
        params
        and all("lora_" in k for k, v in model.named_parameters() if v.requires_grad),
        "Base not frozen",
    )
    tokenized = [tokenize(tok, m, q.length) for m in train + valid]
    n = len(train)
    batches = []
    rng = random.Random(q.seed)
    for epoch in range(q.epochs):
        ids = list(range(n))
        rng.shuffle(ids)
        batches.extend(ids[i : i + q.accumulation] for i in range(0, n, q.accumulation))
    total = len(batches)
    opt = torch.optim.AdamW(params, lr=q.lr)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, total)

    def tensor(x):
        return torch.tensor([x], device=device)

    def loss(i):
        x, y = tokenized[i]
        return model(input_ids=tensor(x), labels=tensor(y)).loss.float()

    def ckpts():
        return sorted(p.glob("step-*.pt"))

    step = 0
    signature = sha(encode(q.model_dump()))
    if ckpts():
        state = torch.load(ckpts()[-1], map_location="cpu", weights_only=True)
        ensure(state["spec"] == signature, "Checkpoint mismatch")
        set_peft_model_state_dict(model, state["adapter"])
        opt.load_state_dict(state["opt"])
        scheduler.load_state_dict(state["scheduler"])
        torch.set_rng_state(state["rng"])
        if not tiny:
            torch.cuda.set_rng_state(state["gpu"])
        step = state["step"]
        metrics.update(state["metrics"])
        del state

    def save():
        emit(checkpoint=step)
        tmp = p / "saving.tmp"
        torch.save(
            {
                "step": step,
                "spec": signature,
                "adapter": get_peft_model_state_dict(
                    model, save_embedding_layers=False
                ),
                "opt": opt.state_dict(),
                "scheduler": scheduler.state_dict(),
                "rng": torch.get_rng_state(),
                "gpu": None if tiny else torch.cuda.get_rng_state(),
                "metrics": metrics,
            },
            tmp,
        )
        tmp.replace(p / f"step-{step:07d}.pt")
        for f in ckpts()[: -q.keep]:
            f.unlink()

    def handle():
        while True:
            cmd = read(p / "control.json", "run")
            if cmd == "hibernate":
                save()
                raise SystemExit(75)
            if cmd == "checkpoint":
                if not (p / "saved").exists():
                    save()
                    (p / "saved").touch()
            else:
                (p / "saved").unlink(missing_ok=True)
            if cmd != "pause":
                (p / "paused").unlink(missing_ok=True)
                return
            (p / "paused").touch()
            time.sleep(0.2)

    emit(
        total=total,
        step=step,
        assistant_tokens=sum(v != -100 for _, y in tokenized[:n] for v in y),
    )
    model.train()
    # A backward pass on the longest example checks memory before updating anything.
    if not step:
        prng = torch.get_rng_state()
        gpu = None if tiny else torch.cuda.get_rng_state()
        loss(max(range(len(tokenized)), key=lambda i: len(tokenized[i][0]))).backward()
        opt.zero_grad(set_to_none=True)
        torch.set_rng_state(prng)
        if not tiny:
            torch.cuda.set_rng_state(gpu)

    def evaluate():
        model.eval()
        ev = 0.0
        with torch.inference_mode():
            for i in range(n, len(tokenized)):
                handle()
                ev += float(loss(i)) / len(valid)
        emit(eval_loss=ev, eval_step=step)
        model.train()

    if (
        step
        and step % math.ceil(n / q.accumulation) == 0
        and metrics.get("eval_step") != step
    ):
        evaluate()
    while step < total:
        handle()
        t = time.monotonic()
        ids = batches[step]
        val = 0.0
        for i in ids:
            v = loss(i) / len(ids)
            v.backward()
            val += float(v.detach())
        grad = float(torch.nn.utils.clip_grad_norm_(params, 1, error_if_nonfinite=True))
        opt.step()
        scheduler.step()
        opt.zero_grad(set_to_none=True)
        step += 1
        duration = max(0.0001, time.monotonic() - t)
        emit(
            step=step,
            epoch=step * q.epochs / total,
            loss=val,
            grad=grad,
            lr=opt.param_groups[0]["lr"],
            tokens_s=sum(len(tokenized[i][0]) for i in ids) / duration,
            remaining_s=(total - step) * duration,
        )
        if step % (math.ceil(n / q.accumulation)) == 0:
            evaluate()
        if step % q.every == 0 or step == total:
            save()
    handle()
    dest = p / "adapter"
    dest.mkdir(exist_ok=True)
    model.save_pretrained(dest, safe_serialization=True, save_embedding_layers=False)
    model.eval()
    answers = []
    with torch.inference_mode():
        for m in valid[: q.trials]:
            group = []
            for arm in range(4):
                handle()
                prompt = (
                    [{"role": "system", "content": q.instruction}] if arm % 2 else []
                ) + m[:1]
                if tiny:
                    ids = [1, *(" ".join(x["content"] for x in prompt)).encode(), 3]
                else:
                    ids = tok.apply_chat_template(
                        prompt,
                        tokenize=True,
                        add_generation_prompt=True,
                        enable_thinking=False,
                    )
                x = tensor(ids)
                with model.disable_adapter() if arm < 2 else nullcontext():
                    y = model.generate(
                        x,
                        attention_mask=torch.ones_like(x),
                        do_sample=False,
                        max_new_tokens=6 if tiny else 128,
                        pad_token_id=0 if tiny else tok.eos_token_id,
                        use_cache=True,
                    )[0, len(ids) :].tolist()
                group.append(
                    "CPU fixture · " + " ".join(map(str, y))
                    if tiny
                    else tok.decode(y, skip_special_tokens=True)
                )
            answers.append(group)
    write(dest / "answers.json", answers)
    versions = {
        lib: importlib.metadata.version(lib)
        for lib in ["torch", "peft", "transformers", "accelerate", "safetensors"]
        + (["bitsandbytes"] if q.method == "qlora" else [])
    }
    write(
        dest / "report.json",
        dict(
            steps=step,
            versions=versions,
            hip=torch.version.hip,
            device="CPU" if tiny else torch.cuda.get_device_name(),
            checks={k: sha((p / k).read_bytes()) for k in FILES},
            **metrics,
        ),
    )
    if q.gguf:
        subprocess.run(
            [
                sys.executable,
                os.environ["FORGE_CONVERTER"],
                "--base",
                str(source),
                "--outfile",
                str(dest / "adapter.gguf"),
                str(dest),
            ],
            check=True,
            timeout=900,
        )
    with zipfile.ZipFile(p / "result.tmp", "w") as z:
        z.write(p / "job.json", "job.json")
        for f in [
            "adapter_config.json",
            "adapter_model.safetensors",
            "report.json",
            "answers.json",
        ] + (["adapter.gguf"] if q.gguf else []):
            z.write(dest / f, f)
    (p / "result.tmp").replace(p / "result.zip")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
