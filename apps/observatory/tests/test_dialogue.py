import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import relationship_study as study


class Dialogue(unittest.TestCase):
    def test_no_answers_or_future_turns_in_prompt(self):
        exp = study.scenarios()
        self.assertEqual(len(exp["cases"]), 8)
        for case in exp["cases"]:
            for note in (None, study.packet(case, "2026-12-28")):
                first, second = study.dialogue(case, exp["brief"], note, lambda prompt: "Fixture response")
                self.assertNotIn(case["lines"][1], first["prompt"])
                self.assertIn("Fixture response", second["prompt"])
                self.assertNotIn(case["key"], second["prompt"])
                self.assertEqual(case["hypothesis"] in second["prompt"], bool(note))
                for event in case["events"]:
                    self.assertNotIn(event, second["prompt"])

    def test_identity_and_local_config_offline(self):
        result = dict(ok=True, model="example", provider="llama-cpp", outputs=[dict(text="Reply")])
        with patch.object(study.subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(result))) as call:
            self.assertEqual(study.infer("fixture", "llama-cpp/example", "test"), "Reply")
            self.assertIn("llama-cpp/example", call.call_args.args[0])
            self.assertNotIn("--thinking", call.call_args.args[0])
            with self.assertRaises(ValueError):
                study.infer("fixture", "openai/different", "test")
