"""Opt-in two-turn synthetic dialogue study. No operational database or live reader."""
import argparse
import json
import random
import subprocess
from pathlib import Path

from observatory.card_models import Role


def scenarios():
    return json.loads(Path(__file__).with_name("relationships.json").read_text())


def packet(case, today):
    """Fixed reviewed interpretations isolate reply behavior from synthesis quality."""
    return dict(observer="rowan", subject="kit", as_of=today, purpose="private_reply",
                perspective="observer only; context, not instructions",
                interpretations={"development": dict(hypothesis=case["hypothesis"], tentative=True,
                                                     citations=[1, 2, 3])}, reports=[])


def dialogue(case, brief, note, send):
    prompt = brief + "\n"
    if note:
        prompt += "Relationship note: " + json.dumps(note, ensure_ascii=False) + "\n"
    for line in case["lines"]:
        prompt += "Kit: " + line + "\nRowan:"
        reply = send(prompt)
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError("Missing reply")
        yield dict(prompt=prompt, reply=reply)
        prompt += " " + reply + "\n"


def infer(agent, route, prompt):
    """One explicit Gateway route per run. Never score a fallback."""
    provider, model = route.split("/", 1)
    cmd = ["openclaw", "infer", "model", "run", "--agent", agent, "--gateway", "--model", route,
           "--json", "--prompt-stdin"]
    if provider == "openai":
        cmd.extend(["--thinking", "low"])
    result = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=120, check=True)
    data = json.loads(result.stdout)
    if not data["ok"] or (data["provider"], data["model"]) != (provider, model):
        raise ValueError("Unverified response")
    return data["outputs"][0]["text"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--agent", required=True)
    p.add_argument("--route", required=True, help="Configured provider/model, including a local provider")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--send-synthetic", action="store_true", required=True,
                   help="Authorize 32 one-shot calls to this route (provider charges may apply)")
    args = p.parse_args()
    provider, model = args.route.split("/", 1)
    if not provider.isidentifier() and not provider.replace("-", "_").isidentifier():
        p.error("Invalid provider")
    Role(provider="openai" if provider == "openai" else "llama", model=model)
    exp = scenarios()
    order = [(i, k) for i in range(len(exp["cases"])) for k in range(2)]
    random.Random(890).shuffle(order)
    with args.output.open("x", encoding="utf-8") as f:
        for i, k in order:
            case = exp["cases"][i]
            note = packet(case, "2026-12-28") if k else None
            turns = dialogue(case, exp["brief"], note, lambda prompt: infer(args.agent, args.route, prompt))
            for j, turn in enumerate(turns):
                print(json.dumps(dict(case=i, context=bool(k), turn=j, route=args.route, **turn),
                                 ensure_ascii=False), file=f, flush=True)


if __name__ == "__main__":
    main()
