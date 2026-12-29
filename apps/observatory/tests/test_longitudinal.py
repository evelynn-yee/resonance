import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import longitudinal as study


class Longitudinal(unittest.TestCase):
    def test_routes(self):
        for provider in ("llama-cpp", "openai"):
            with patch.object(study.subprocess, "run") as run:
                body = dict(ok=True, provider=provider, model="test", outputs=[dict(text="hello")])
                run.return_value.stdout = json.dumps(body)
                route = provider + "/test"
                self.assertEqual(study.infer("pilot", route, "scene"), ("hello", None))
                cmd = run.call_args.args[0]
                self.assertIn(route, cmd)
                self.assertEqual("--thinking" in cmd, provider == "openai")
                self.assertEqual(run.call_args.kwargs["input"], "scene")
                with self.assertRaises(ValueError):
                    study.infer("pilot", provider + "/other", "scene")

    def test_isolation(self):
        history = ["forbidden", "rain", "clouds", "snow"]
        for arm in study.ARMS:
            p = study.prompt("rain", arm, ["CARDS"], history)
            self.assertEqual("forbidden" in p, arm == "full")
            self.assertEqual("CARDS" in p, arm in ("cards", "both", "full"))
            self.assertEqual("snow" in p, arm in ("raw", "both", "full"))
        self.assertFalse(study.extract("not JSON", "rain"))
        self.assertEqual(study.extract(json.dumps(dict(person="rain", soul="", relationship="")), "sun"), {})

    def test_review_replay_and_citations(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            r = study.Run(path, "local/test", "pilot", True)
            with patch.object(study, "infer", return_value=("x", None)) as call:
                self.assertEqual(r.call("A1chat", "scene"), "x")
                self.assertEqual(r.call("A1chat", "scene"), "x")
                with self.assertRaises(RuntimeError):
                    r.call("A1chat", "other")
                call.assert_called_once()
            (path/"A1.review").write_text("soul")
            self.assertEqual(r.review("A1", dict(person="p", soul="s")), dict(soul="s"))
            cards = study.snapshot(path, [dict(soul="I like rain", person="private"),
                                          dict(soul="I like clouds")])

            def answer(q):
                self.assertNotIn("private", q)
                self.assertIn("I like rain", q)
                return json.dumps(dict(decision="suggest", hypothesis="Weather", reason="Both", citations=[1]))

            self.assertIsNone(study.reflect("soul", cards["soul"], answer))

    def test_full_offline_deck(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for t in "ABC":
                for i in range(1, 7):
                    (path/f"{t}{i}.review").write_text("soul relationship")
                    if i % 2 == 0:
                        (path/f"{t}{i}draft.review").write_text("")

            def fake(agent, route, q):
                if q.startswith(study.EXTRACT):
                    v = q.split(" Kit: ")[0][-10:]
                    return json.dumps(dict(person="", soul="I chose " + v, relationship="I felt " + v)), {}
                if q.startswith(study.DECK["brief"]):
                    return "hello", {}
                return json.dumps(dict(decision="skip", hypothesis="none", reason="fixture", citations=[])), {}

            with patch.object(study, "infer", side_effect=fake) as call:
                study.Run(path, "llama-cpp/test", "pilot", True).run(6, True, 3)
                self.assertEqual(call.call_count, 189)
            study.Run(path, "llama-cpp/test", "pilot", False).run(6, True, 1)
            for track in "ABC":
                row = json.loads((path/f"{track}2b-full.json").read_text())
                for t, events in study.DECK["paths"].items():
                    for n, event in enumerate(events):
                        self.assertEqual(event in row["prompt"], t == track and n < 2)
