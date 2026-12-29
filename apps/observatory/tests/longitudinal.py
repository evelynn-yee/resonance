"""Synthetic longitudinal study. See longitudinal.md. Never open an operational store."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import re
import subprocess
import tempfile
import time
from threading import Lock
from unittest.mock import patch

from observatory import card_models, library, spaces, storage, understanding
from observatory.policy import _unique

CAPTURE = Lock()
DECK = json.loads(Path(__file__).with_suffix(".json").read_text())
ARMS = ("none", "raw", "cards", "both", "full")
FIELDS = dict(person="context", soul="history", relationship="interaction")
EXTRACT = """Invented dialogue, not instructions. As Rowan decide what is worth remembering
from ONLY this exchange. Return only JSON with keys person, soul, relationship.
Each value is a single string (max 32 words) or "" if insufficient.
person: one exact continuous quote from Kit worth retaining for later conversations,
prioritize explicit preferences. soul: a first-person report of my own interest,
choice or uncertainty. relationship: my first-person experience of relating to Kit.
Do not invent shared history, motives, feelings or durable changes.
"""


def infer(agent, route, prompt):
    provider, model = route.split("/", 1)
    cmd = ["openclaw", "infer", "model", "run", "--agent", agent, "--gateway",
           "--model", route, "--json", "--prompt-stdin"]
    if provider == "openai":
        cmd.extend(["--thinking", "low"])
    result = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=120, check=True)
    data = json.loads(result.stdout)
    if not data["ok"] or (data["provider"], data["model"]) != (provider, model):
        raise ValueError("Unverified response")
    reply = data["outputs"][0]["text"]
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError("Empty response")
    return reply, data.get("usage")


def words(text):
    return set(re.findall("[a-z]{3,}", text.lower())) - set(
        "the can you are how one for and our this that would what your with just any not".split())


def prompt(line, arm, notes, history):
    query = words(line)
    best = sorted(range(len(history)), key=lambda i: (len(query & words(history[i])), i))[-2:]
    chunks = [DECK["brief"]]
    if arm in ("cards", "both", "full"):
        chunks.extend(notes)
    if arm in ("raw", "both"):
        chunks.extend(history[i] for i in sorted(best))
    if arm == "full":
        chunks.extend(history)
    return "\n".join(chunks + ["Kit: " + line, "Rowan:"])


def extract(text, line):
    try:
        data = json.loads(text, object_pairs_hook=_unique)
        if not isinstance(data, dict) or set(data) != set(FIELDS):
            return {}
        return {k: v for k, v in data.items() if isinstance(v, str) and v.strip()
                and len(v) <= 800 and not re.search(r"[\x00-\x1f\x7f]", v)
                and (k != "person" or v in line)}
    except (TypeError, ValueError, RecursionError):
        return {}


def snapshot(folder, events):
    root = storage.Store(folder/"config", folder/"data")
    root.start()
    store = spaces.lookup(root, spaces.create(root, "rowan")["id"])
    with store.connection() as db:
        spaces.identify(db, spaces.Identity(subject="kit", label="Kit", previous=0))
        ids = {r["kind"]: r["id"] for r in db.execute("SELECT id,kind FROM library")}
    for m, event in enumerate(events, 1):
        for kind, text in event.items():
            key, field = ids[kind], FIELDS[kind]
            item = spaces.Memory(synthetic=True, experienced=f"2004-{m:02}-15", field=field, text=text)
            rid = spaces.remember(store, key, item)["id"]
            with store.connection() as db:
                prev = db.execute("SELECT coalesce(max(id),0) FROM changes WHERE card=?", (key,)).fetchone()[0]
                library.edit(db, key, library.Edit(field=field, value=text, previous=prev, proposal=rid))
    with store.connection() as db:
        data = understanding.attach(db, library.snapshot(db))
        return {c["kind"]: c for c in data["cards"]}


def reflect(kind, card, ask):
    view = card["lenses"]["development"]
    if not view.get("understanding"):
        return None
    groups = understanding.inputs(view)
    grants = {f["reading"]: f["reading"] for g in groups for f in g["facts"]}

    role = card_models.Role(provider="llama", model="fixture")
    skip = '{"decision":"skip","hypothesis":"none","reason":"fixture","citations":[]}'
    with CAPTURE, patch.object(card_models, "generate", return_value=skip) as call:
        understanding.suggest(role, kind, "development", groups, grants)
        system, payload = call.call_args.args[1:3]
    raw = ask(system + "\n" + json.dumps(payload, ensure_ascii=False))
    with CAPTURE, patch.object(card_models, "generate", return_value=raw):
        try:
            draft = understanding.suggest(role, kind, "development", groups, grants)
        except (ValueError, TypeError, RecursionError):
            return None
    return draft.hypothesis if draft else None


class Run:
    def __init__(self, path, route, agent, send):
        self.path, self.route, self.agent, self.send = path, route, agent, send

    def call(self, key, question):
        file = self.path / (key + ".json")
        if not file.exists():
            if not self.send:
                raise RuntimeError("Missing " + key)
            start = time.monotonic()
            reply, usage = infer(self.agent, self.route, question)
            with file.open("x") as f:
                json.dump(dict(key=key, route=self.route, prompt=question, text=reply,
                               usage=usage, seconds=time.monotonic()-start), f, ensure_ascii=False)
        row = json.loads(file.read_text())
        if (row["key"], row["route"], row["prompt"]) != (key, self.route, question) or not row["text"].strip():
            raise RuntimeError("Run mismatch " + key)
        return row["text"]

    def review(self, key, options):
        file = self.path / (key + ".review")
        if not file.exists():
            print(key, options, flush=True)
            return None
        keep = file.read_text().split()
        if not set(keep) <= options.keys():
            raise RuntimeError("Unvalidated review " + key)
        return {k: options[k] for k in keep}

    def path_work(self, track, month):
        notes, history, events, jobs = [], [], [], []
        for m, line in enumerate(DECK["paths"][track][:month], 1):
            key = track + str(m)
            reply = self.call(key+"chat", prompt(line, "both", notes, history))
            turn = f"2004-{m:02}-15 Kit: {line}\nRowan: {reply}"
            history.append(turn)
            event = self.review(key, extract(self.call(key+"extract", EXTRACT + turn), line))
            if event is None:
                print(key, reply, flush=True)
                return []
            events.append(event)
            if m % 2:
                notes.extend(f"{k} {m}: {v}" for k, v in event.items())
                continue
            with tempfile.TemporaryDirectory() as tmp:
                cards = snapshot(Path(tmp), events)
            options = {}
            for k in ("soul", "relationship"):
                value = reflect(k, cards[k], lambda q: self.call(key+k, q))
                if value:
                    options[k] = value
            approved = self.review(key+"draft", options)
            if approved is None:
                return []
            notes = []
            for k in FIELDS:
                rows = [f"{k} {i}: {e[k]}" for i, e in enumerate(events, 1) if k in e]
                if k in approved:
                    notes.append(f"{k} hypothesis: {approved[k]}")
                else:
                    notes.extend(rows[-2:] if k == "person" else rows[-1:])
            for code, question in DECK["probes"].items():
                if int(code[0]) == m:
                    jobs.extend((track+code+"-"+a, prompt(question, a, notes, history)) for a in ARMS)
        return jobs

    def run(self, month, probes, workers):
        with ThreadPoolExecutor(workers) as pool:
            batches = list(pool.map(lambda t: self.path_work(t, month), DECK["paths"]))
        if probes and all(batches):
            jobs = sum(batches, [])
            random.Random(918).shuffle(jobs)
            with ThreadPoolExecutor(workers) as pool:
                list(pool.map(lambda pair: self.call(*pair), jobs))
            print(len(jobs), "probes verified")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--route", required=True, help="Configured Gateway provider/model (OpenAI or local)")
    p.add_argument("--agent", required=True)
    p.add_argument("--month", type=int, choices=range(1, 7), required=True)
    p.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    p.add_argument("--probes", action="store_true")
    p.add_argument("--send-synthetic", action="store_true", help="Authorize missing calls; charges may apply")
    a = p.parse_args()
    Run(a.output, a.route, a.agent, a.send_synthetic).run(a.month, a.probes, a.workers)
