"""Wire types shared by controller, agent and isolated trainer."""

import hashlib
import io
import json
import re
import zipfile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

VERSION = "0.2.1"
MODELS = ("tiny", "Qwen/Qwen3-4B-Instruct-2507", "Qwen/Qwen3-8B")
FILES = ("train.jsonl", "eval.jsonl")
MAX_ZIP = 16 * 1024**2
CHUNK = 4 * 1024**2


def sha(b):
    return hashlib.sha256(b).hexdigest()


def encode(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def ensure(cond, msg):
    if not cond:
        raise ValueError(msg)


class Wire(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, str_strip_whitespace=True, strict=True
    )


class Job(Wire):
    name: str = Field(min_length=1, max_length=80)
    data: str = Field(pattern="^[a-f0-9]{64}$")
    model: Literal["tiny", "Qwen/Qwen3-4B-Instruct-2507", "Qwen/Qwen3-8B"] = "tiny"
    revision: str = "fixture-v1"
    method: Literal["lora", "qlora"] = "lora"
    rank: int = Field(default=16, ge=1, le=64)
    alpha: int = Field(default=32, ge=1, le=128)
    dropout: float = Field(default=0.05, ge=0, le=0.5)
    lr: float = Field(default=5e-5, ge=1e-7, le=0.002)
    epochs: int = Field(default=2, ge=1, le=10)
    length: int = Field(default=2048, ge=64, le=4096)
    accumulation: int = Field(default=16, ge=1, le=64)
    every: int = Field(default=50, ge=1, le=500)
    keep: int = Field(default=3, ge=1, le=5)
    seed: int = Field(default=42, ge=1, le=2147483647)
    instruction: str = Field(
        default="Be candid, warm and concise. Question assumptions when warranted.",
        min_length=1,
        max_length=800,
    )
    trials: int = Field(default=3, ge=1, le=10)
    gguf: bool = False

    @model_validator(mode="after")
    def verify(self):
        if self.model == "tiny":
            ensure(
                self.revision == "fixture-v1"
                and not self.gguf
                and self.method == "lora",
                "Tiny is a CPU plumbing test only",
            )
        else:
            ensure(re.fullmatch("[a-f0-9]{40}", self.revision), "Pin full HF commit")
        return self

    def estimate(self):
        if self.model == "tiny":
            return 0
        n = 4 if "4B-" in self.model else 8
        return round(
            n * (0.7 if self.method == "qlora" else 2)
            + 2
            + self.length / 1024
            + self.rank / 16,
            1,
        )


class Pair(Wire):
    code: str = Field(max_length=128)
    name: str = Field(min_length=1, max_length=64)


RECOVERY_MODELS = (*MODELS[1:], "Qwen/Qwen4-35B-A3B")


class Target(Wire):
    model: str
    revision: str = Field(pattern="^[a-f0-9]{40}$")
    quant: Literal["Q4_K_M", "Q3_K_M", "Q2_K", "Q3_K_S", "IQ2_XXS"]
    fingerprint: str = Field(pattern="^[a-f0-9]{64}$")
    experts: bool = False
    matrices: int = Field(ge=1, le=1024)

    @model_validator(mode="after")
    def verify_model(self):
        ensure(self.model in RECOVERY_MODELS, "Unsupported recovery model")
        ensure(
            not self.experts or self.model == RECOVERY_MODELS[-1],
            "Expert pass is Qwen4 only",
        )
        return self


class Recovery(Target):
    name: str = Field(min_length=1, max_length=80)
    method: Literal["recover"] = "recover"
    rank: Literal[4, 8, 16, 32, 64] = 16

    @model_validator(mode="after")
    def size_limit(self):
        ensure(not self.experts or self.rank == 4, "Routed expert mode uses rank 4")
        return self

    def target(self):
        return self.model_dump(include=set(Target.model_fields))


def recovering(spec):
    return spec["method"] == "recover"


class Poll(Wire):
    targets: list[Target] = Field(default_factory=list, max_length=128)
    version: Literal["0.2.1"]
    ready: bool
    hardware: dict
    models: list[str] = Field(max_length=8)
    staged: list[str] = Field(default_factory=list, max_length=128)
    qlora: bool = False
    gguf: bool = False


class Tick(Wire):
    status: Literal["running", "paused", "sleeping", "failed", "uploading"]
    metrics: dict = {}
    note: str = Field(default="", max_length=300)


class Upload(Wire):
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    size: int = Field(gt=0, le=2 * 1024**3)


class Vote(Wire):
    index: int
    choice: int = Field(ge=-1, le=3)
    comment: str = Field(max_length=500, default="")


def rows(raw):
    out = []
    for line in raw.decode("utf8").splitlines():
        obj = json.loads(line)
        ensure(
            set(obj) == {"messages"}
            and type(obj["messages"]) == list
            and len(obj["messages"]) == 2,
            "Expected two messages",
        )
        for role, m in zip(("user", "assistant"), obj["messages"]):
            ensure(
                set(m) == {"role", "content"}
                and m["role"] == role
                and type(m["content"]) == str
                and 0 < len(m["content"].strip()) <= 32000,
                "Invalid role or content",
            )
            ensure(
                not re.search(r"<\||\|>|<think>|</think>", m["content"]),
                "Remove control tokens",
            )
        out.append(obj["messages"])
    return out


def inspect_bundle(raw):
    ensure(len(raw) <= MAX_ZIP, "Archive too large")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        ensure(
            sorted(z.namelist()) == sorted((*FILES, "lineage.local.json"))
            and sum(i.file_size for i in z.infolist()) <= MAX_ZIP
            and all(
                i.compress_type in (0, 8) and not i.flag_bits & 1 for i in z.infolist()
            ),
            "Expected Distillery ZIP",
        )
        meta = json.loads(z.read("lineage.local.json"))
        ensure(type(meta["synthetic"]) is bool, "Expected a boolean data origin")
        items = {k: z.read(k) for k in FILES}
    checks = {k: sha(v) for k, v in items.items()}
    ensure(checks == meta["checksums"], "Checksum mismatch")
    counts = {}
    prompts = set()
    sources = {}
    ids = set()
    for f, buf in items.items():
        split = f.split(".")[0]
        records = rows(buf)
        counts[split] = len(records)
        refs = [r for r in meta["rows"] if r["split"] == split]
        ensure(len(refs) == len(records), "Lineage mismatch")
        for r, m in zip(refs, records):
            key = " ".join(m[0]["content"].casefold().split())
            ensure(
                key not in prompts and r["example"] not in ids and r["refs"],
                "Repeated prompt/example or missing source",
            )
            prompts.add(key)
            ids.add(r["example"])
            for ref in r["refs"]:
                for value in (("source", ref["source"]), ("hash", ref["digest"])):
                    ensure(
                        value[1] and sources.setdefault(value, split) == split,
                        "Source leakage",
                    )
    ensure(
        len(meta["rows"]) == sum(counts.values()) <= 500 and counts["train"] > 0,
        "Expected 1–500 examples including training",
    )
    return dict(id=sha(encode(meta)), synthetic=meta["synthetic"], checks=checks, **counts), items


def fixture():
    data = {}
    refs = []
    pairs = [
        ("My lamp broke. I just want to vent.", "Oh, that is frustrating."),
        (
            "The lamp is out. What should I check?",
            "Unplug it first, then check the bulb.",
        ),
        ("I am tired of fixing my keyboard.", "Sounds like you need a break."),
        ("How do I fix a stuck key?", "Turn the keyboard off before cleaning it."),
    ]
    for i, f in enumerate(FILES):
        data[f] = b""
        for j, (u, a) in enumerate(pairs[2 * i : 2 * i + 2]):
            data[f] += (
                encode(
                    {
                        "messages": [
                            {"role": "user", "content": u},
                            {"role": "assistant", "content": a},
                        ]
                    }
                )
                + b"\n"
            )
            refs.append(
                {
                    "split": f.split(".")[0],
                    "example": str(2 * i + j),
                    "refs": [{"source": str(i), "digest": sha(u.encode())}],
                }
            )
    data["lineage.local.json"] = encode(
        {
            "synthetic": True,
            "rows": refs,
            "checksums": {k: sha(v) for k, v in data.items()},
        }
    )
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in data.items():
            z.writestr(k, v)
    return b.getvalue()
