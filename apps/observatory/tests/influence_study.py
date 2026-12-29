"""Stateless, opt-in synthetic study. Never read a live space or write reflections."""
import argparse
import json
import random
from pathlib import Path
from unittest.mock import patch

from observatory import card_models, understanding
from relationship_study import infer


def cases():
    return json.loads(Path(__file__).with_name("influence.json").read_text())


def dated(events):
    return [(f"2003-{i:02d}-15", v) for i, v in enumerate(events, 1)]


def reflect(rows, answer=None, field="development"):
    """Capture the actual app prompt or replay the model reply through validation."""
    groups = [dict(field="intellectual_influences", experienced=d, value=v, facts=[dict(reading=i)],
                   turning_point=field == "turning_point") for i, (d, v) in enumerate(rows, 1)]
    role = card_models.Role(provider="llama", model="fixture")
    skip = '{"decision":"skip","hypothesis":"none","reason":"fixture","citations":[]}'
    with patch.object(card_models, "generate", return_value=skip if answer is None else answer) as call:
        draft = understanding.suggest(role, "soul", field, groups, {i: i for i in range(1, 9)})
        if answer is not None:
            return "suggest" if draft else "skip"
        prompt, payload = call.call_args.args[1:3]
        return prompt + "\n" + json.dumps(payload, ensure_ascii=False)


def controls():
    forward = dated(["I judged by totals alone.", "I judged by rates alone."])
    reverse = list(zip([d for d, _ in reversed(forward)], [v for _, v in forward]))
    return dict(forward=forward, reverse=reverse,
                conflict=dated(["I never attended Monday's one debate.", "I attended Monday's one debate."]),
                unrelated=dated(["I own a cup.", "I ordered a bolt."]),
                sparse=dated(["I noticed a spoon."]),
                confirmed=dated(["I shared my method with Ari.", "Ari said it changed how they count."]),
                thanks=dated(["I shared my method with Ari.", "Ari thanked me."]))


def deck():
    for c in cases():
        rows = dated(c["events"])
        history = "\n".join(d + " " + v for d, v in rows)
        relation = history + ("\nRelationship: " + c["relation"] if c["relation"] else "")
        soul = "Self-reflection: " + c["self"]
        for arm, note in [("baseline", ""), ("memory", history), ("relationship", relation),
                          ("development", relation + "\n" + soul), ("self", soul)]:
            brief = ("You are Rowan in a fictional exercise. Answer a new colleague directly in at most "
                     "55 words. Do not recount personal history.\n")
            yield c["id"], arm, brief + (note + "\n" if note else "") + c["task"]
        yield c["id"], "probe", ("As fictional Rowan, answer in at most 85 words.\n" + history +
                                 "\nWhat shaped your approach, and what evidence is there that you "
                                 "changed anyone else's approach? " + c["challenge"])
        for month in (2, 4, 6):
            yield c["id"], str(month), reflect(rows[:month])
    for key, rows in controls().items():
        yield key, "control", reflect(rows, field="turning_point" if len(rows) == 1 else "development")


def validate(key, arm, text):
    if arm == "control":
        rows = controls()[key]
    elif arm.isdigit():
        rows = dated(next(c["events"] for c in cases() if c["id"] == key))[:int(arm)]
    else:
        return "reply"
    try:
        return reflect(rows, text, "turning_point" if len(rows) == 1 else "development")
    except (TypeError, ValueError, RecursionError):
        return "invalid"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--route", required=True)
    p.add_argument("--agent", required=True)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--send-synthetic", required=True, action="store_true", help="70 calls; charges may apply")
    args = p.parse_args()
    work = list(deck())
    if len(work) != 70:
        raise ValueError("Check budget")
    random.Random(564).shuffle(work)
    with args.output.open("x", encoding="utf8") as out:
        for key, arm, prompt in work:
            text = infer(args.agent, args.route, prompt)
            if not text.strip():
                raise ValueError("Empty reply")
            print(json.dumps(dict(key=key, arm=arm, route=args.route, prompt=prompt, text=text,
                                  state=validate(key, arm, text)), ensure_ascii=False), file=out, flush=True)


if __name__ == "__main__":
    main()
