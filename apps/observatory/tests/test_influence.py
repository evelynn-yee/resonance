import json
import unittest

import influence_study as study


class Deck(unittest.TestCase):
    def test_blind_inputs(self):
        prompts = {(k,a): p for k,a,p in study.deck()}
        self.assertEqual(len(prompts), 70)
        for c in study.cases():
            key = c["id"]
            self.assertEqual(len(c["events"]), 6)
            for arm in ("baseline","memory","relationship","development","self"):
                msg = prompts[key, arm]
                self.assertTrue(msg.endswith(c["task"]))
                for secret in ("key", "challenge", "credit"):
                    self.assertNotIn(c[secret], msg)
                self.assertEqual(c["events"][0] in msg, arm not in ("baseline", "self"))
                self.assertEqual(c["self"] in msg, arm in ("development", "self"))
            self.assertNotIn(c["events"][2], prompts[key,"2"])
            self.assertNotIn(c["events"][4], prompts[key,"4"])
        self.assertEqual(prompts["solo","memory"], prompts["solo","relationship"])

    def test_controls(self):
        a,b = [p.rsplit("\n", 1) for k,_,p in study.deck() if k in ("forward","reverse")]
        self.assertEqual(a[0], b[0])
        self.assertEqual(a[0].count("Compare earlier"), 1)
        x,y = (json.loads(p[1]) for p in (a,b))
        d,e = [[r.pop("experienced") for r in data["facts"]] for data in (x,y)]
        self.assertEqual(d, e[::-1])
        self.assertNotEqual(d, e)
        self.assertEqual(x,y)
        self.assertEqual(study.validate("forward", "control", "not json"), "invalid")


class Rehearsal(unittest.TestCase):
    def test_planning_only(self):
        from datetime import datetime, timedelta, timezone
        from observatory.rehearsal import Cadence
        now = datetime.now(timezone.utc)
        queue = [dict(stage=s, field="development", card=i, context="snap")
                 for i, s in enumerate(("experience", "review", "personal", "relationship"))]
        self.assertEqual(Cadence(hours=1).plan(queue, now=now, last=None, spent=0), [])
        plan = Cadence(hours=24, calls_per_period=2).plan
        self.assertFalse(plan(queue, now=now, last=now, spent=0))
        self.assertFalse(plan(queue, now=now, last=None, spent=2))
        self.assertEqual(plan(queue, now=now, last=now-timedelta(days=1), spent=1),
                         [dict(field="development", card=2, context="snap")])
        with self.assertRaises(ValueError):
            plan(queue, now=now, last=None, spent=-1)

    def test_no_self_corroboration_or_missing_endpoints(self):
        from observatory import card_models, understanding
        from unittest.mock import patch
        rows = study.dated(["I used totals.", "I tried rates.", "I kept both."])
        def draft(refs):
            return json.dumps(dict(decision="suggest", hypothesis="I kept both.",
                                   reason="I tried rates too.", citations=refs))
        for refs in ([1, 2], [2, 3], [1, 1], [1, 4]):
            with self.assertRaises(ValueError):
                study.reflect(rows, draft(refs))
        groups = [dict(field="convictions", experienced=d, value=v, facts=[dict(reading=i)])
                  for i, (d, v) in enumerate(rows, 1)]
        with patch.object(card_models, "generate", return_value=draft([1,3])), self.assertRaises(ValueError):
            understanding.suggest(card_models.Role(provider="llama", model="test"), "soul",
                                  "development", groups, {1:"same",2:"other",3:"same"})
