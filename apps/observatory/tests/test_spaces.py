"""Synthetic HTTP, migration, clock and model-boundary tests."""
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import test_foundation
from observatory import (card_models, context, interpret, library, reconsider, relationship, spaces,
                         storage, understanding)
from observatory.processor import Reject
from observatory.verify import verify


def day(age=0):
    return (date.fromisoformat(spaces.now()[:10]) - timedelta(days=age)).isoformat()


def person(name="kit"):
    return dict(subject=name, label="Kit", aliases=["Finch"], previous=0)


def memory(text, field="trust", age=30):
    return dict(synthetic=True, field=field, experienced=day(age), text=text)


QUERY = dict(subject="kit", purpose="private_reply")


class Web(unittest.TestCase):
    start = test_foundation.Foundation.start
    stop = test_foundation.Foundation.stop
    request = test_foundation.Foundation.request
    base = "/api/v1/spaces"

    def setUp(self):
        test_foundation.Foundation.setUp(self)
        self.a, self.b = [self.new(name) for name in ("rook", "owl")]
        self.ca, self.cb = [self.post(path + "/identities", person())["id"] for path in (self.a, self.b)]
        self.rel = self.a + "/" + str(self.ca)

    def post(self, path, item, code=200):
        return self.request(path, "POST", item, code)

    def new(self, agent):
        return self.base + "/" + self.post(self.base, dict(agent=agent))["id"] + "/cards"

    def bearer(self, token, body=QUERY, code=200, path="/api/v1/context"):
        req = Request(self.url + path, json.dumps(body).encode() if body is not None else None,
                      headers={"Content-Type": "application/json", "Authorization": "Bearer " + token,
                               "X-Observatory": "1"})
        try:
            res = urlopen(req, timeout=5)
        except HTTPError as exc:
            res = exc
        with res:
            self.assertEqual(res.status, code)
            if code == 200:
                self.assertEqual(res.headers["Cache-Control"], "no-store")
                return json.load(res)

    def approve(self, path, item):
        rid = self.post(path + "/memory", item)["id"]
        self.post(path + "/edit", dict(field=item["field"], proposal=rid, value=item["text"], previous=0))

    def test_identity_is_not_a_label_or_alias(self):
        self.post(self.base, dict(agent="rook"), 409)
        self.post(self.base, dict(agent="../not-a-path"), 422)
        self.post(self.a + "/identities", person("rook"), 409)
        self.post(self.a + "/identities", person("second"))
        self.post(self.a + "/identities", dict(person(), previous=1, label="Bird"))
        self.post(self.a + "/identities", dict(person(), previous=1, label="Stale"), 409)
        data = self.request(self.a)
        self.assertEqual(len(data["cards"]), 5)
        self.assertEqual(sum(c["kind"] == "soul" for c in data["cards"]), 1)
        self.assertEqual(data["cards"][2]["id"], self.ca)
        self.assertNotIn("Bird", json.dumps(self.request(self.b)))
        self.assertNotIn("Bird", json.dumps(self.request(self.base)))
        self.assertNotIn("Bird", json.dumps(self.request("/api/v1/cards")))

    def test_personal_memory_origin(self):
        report = dict(scope="personal", text="My invented report", field="trust", experienced=day(3))
        self.post(self.rel + "/memory", dict(report, synthetic=True), 422)
        self.assertEqual(self.post(self.rel + "/memory", report)["state"], "accepted")
        data = self.request(self.a)
        self.assertEqual(data["sources"][0]["scope"], "personal")
        self.assertEqual(data["runs"][0]["state"], "accepted")
        self.post(self.rel + "/memory", memory("Invented legacy report"))
        self.assertEqual({s["scope"] for s in self.request(self.a)["sources"]}, {"synthetic", "personal"})

    def test_rejection_log_is_separate_from_recall(self):
        score = dict(E=3,R=0,P=0,D=0,N=0,V=0,F=0,challenge=False,seed=False,uncertain=False,why='fixture')
        body = dict(scope='personal', experienced=day(),field='trust',text='An unsupported rule',
                    event_id='scene',source_kind='assistant',authorized=True,veto=False,score=score)
        path = self.a + '/rejections'
        self.post(self.rel + '/observations',dict(body,authorized=False),403)
        self.assertFalse(self.request(path)['groups'])
        self.assertEqual(self.post(self.rel + '/observations',body)['decision'],'DERIVED')
        self.assertNotIn(body['text'],json.dumps(self.request(self.a)))
        self.assertNotIn(body['text'],json.dumps(self.post(self.a + '/preview', QUERY)))
        self.assertEqual(self.request(path)['groups'][0]['value'],body['text'])
        self.assertFalse(self.request(self.b + '/rejections')['groups'])
        self.post(path + '/clear',{})
        self.assertFalse(self.request(path)['groups'])

    def test_scored_space_intake(self):
        url = self.rel + '/observations'
        score = dict(E=2, R=0, P=0, D=0, N=0, V=0, F=0, challenge=False,
                     seed=False, uncertain=False, why='A memorable occasion.')
        body = dict(scope='synthetic', experienced=day(), field='trust', text='I felt at ease.',
                    event_id='scene', source_kind='self', authorized=True, veto=False, score=score)
        self.post(url, dict(body, veto=True), 403)
        self.post(url, dict(body, authorized=False), 403)
        self.assertFalse(self.request(self.a)['sources'])
        result = self.post(url, body)
        self.assertEqual(result['state'], 'accepted')
        self.assertEqual(result, self.post(url, body))
        self.post(url, dict(body, text='Different report.'), 409)
        self.assertEqual(len(self.request(self.a)['sources']), 1)
        self.assertFalse(self.request(self.b)['sources'])
        self.assertEqual(self.post(url, dict(body, event_id='two', field='boundaries'))['state'], 'pending')

    def test_reconsideration_http(self):
        for i, text in enumerate(sorted(relationship.EXAMPLES['enduring'][0])):
            self.approve(self.rel, memory(text, ('trust','comfort')[i], 60 + i))
        info = self.request(self.a)['cards'][2]['lenses']['enduring']['understanding']
        uid = self.post(self.rel + '/understand', dict(field='enduring',context=info['context'],revision=None))['id']
        self.post(self.rel + '/understand/' + str(uid), dict(action='approve'))
        prior, = self.request(self.a)['reconsider']
        url = self.rel + '/reconsider/' + str(uid)
        self.post(url, dict(snapshot=prior['snapshot'], revision='missing'), 409)
        self.post(url + '/resolve', dict(snapshot=prior['snapshot'], action='keep'), 409)
        self.assertFalse(self.request(self.b)['reconsider'])
        self.post(self.rel + '/memory', memory('A new counterexample', 'comfort'))
        data = self.request(self.a)
        self.assertIn('reconsider', [step['stage'] for step in data['reflection']])
        self.assertNotEqual(prior['snapshot'], data['reconsider'][0]['snapshot'])
        self.post(url, dict(snapshot=prior['snapshot'], revision='missing'), 409)

    def test_direction_settings_and_restart(self):
        self.post(self.rel + "/edit", dict(field="trust", value="No source", previous=0), 422)
        self.post(self.rel + "/memory", memory("Future", age=-1), 422)
        self.post(self.rel + "/memory", dict(memory("Test"), synthetic=False), 422)
        self.post(self.rel + "/memory", dict(memory("Test"), observer="owl"), 422)
        self.post(self.b + "/" + str(self.ca) + "/memory", memory("Wrong tab"), 404)
        self.approve(self.rel, memory("Private to rook"))
        data = self.request(self.a)
        grant = data["sources"][0]["grant_id"]
        for path, key in ((self.b, self.cb), (self.a, data["cards"][1]["id"])):
            self.post(path + "/" + str(key) + "/route", dict(grant=grant, revision=None), 409)
            self.post(path + "/" + str(key) + "/withdraw/" + grant, {}, 409)
        role = dict(provider="llama", model="only-rook")
        self.post(self.a + "/models", dict(revision=data["pipeline"]["revision"],
                                            roles=dict(router=role, interpreter=role)))
        self.stop(self.proc)
        self.start()
        for marker in ("only-rook", "Private to rook"):
            self.assertIn(marker, json.dumps(self.request(self.a)))
            for path in (self.b, "/api/v1/cards", "/api/v1/records"):
                self.assertNotIn(marker, json.dumps(self.request(path)))

    def test_read_capability_is_not_owner_or_ingest(self):
        self.request(self.rel + "/access", "POST", dict(action="issue"), 403, header=False)
        self.post("/api/v1/context", QUERY, 401)
        self.bearer("testing-credential-not-for-deployment", code=401)
        self.post(self.a + "/identities", person("second"))
        self.approve(self.rel, memory("Prefer quiet", "boundaries"))
        self.approve(self.rel, memory("Only for focus"))
        self.approve(self.b + "/" + str(self.cb), memory("Other observer"))
        self.post(self.rel + "/memory", memory("Unreviewed"))
        grant = self.post(self.rel + "/access", dict(action="issue"))["token"]
        self.bearer(grant, None, 401, self.a)
        self.bearer(grant, {}, 401, self.rel + "/memory")
        self.bearer(grant, dict(QUERY, subject="second"), 401)
        self.bearer(grant, dict(QUERY, subject="Finch"), 401)
        self.bearer(grant, dict(QUERY, purpose="group"), 422)
        self.bearer(grant, dict(QUERY, observer="owl"), 422)
        self.bearer(grant, dict(QUERY, focus="aliases"), 422)
        self.bearer(self.b.split("/")[4] + grant[32:], code=401)
        self.assertNotIn("Only for focus", json.dumps(self.bearer(grant)))
        q = dict(QUERY, focus="trust")
        result = self.bearer(grant, q)
        self.assertEqual(result, self.post(self.a + "/preview", q))
        self.assertEqual([r["value"] for r in result["reports"]], ["Prefer quiet", "Only for focus"])
        self.assertNotIn(grant, json.dumps(self.request(self.a)))
        grant2 = self.post(self.rel + "/access", dict(action="issue"))["token"]
        self.bearer(grant, code=401)
        self.post(self.rel + "/access", dict(action="revoke"))
        self.bearer(grant2, code=401)

    def test_reverse_pair_and_sibling_cards_never_enter_context(self):
        other = self.new("kit")
        reverse = self.post(other + "/identities", person("rook"))["id"]
        self.approve(other + "/" + str(reverse), memory("Reverse trust", "trust"))
        soul, who, _ = self.request(self.a)["cards"]
        self.approve(self.a + "/" + str(soul["id"]), memory("Only my own", "values"))
        self.approve(self.a + "/" + str(who["id"]), memory("Only this person", "interests"))
        with self.subTest("all relationship dimensions"):
            for field in ("trust", "comfort", "affection", "admiration", "playfulness",
                          "mutual_influence", "tension", "boundaries", "shared_history"):
                self.approve(self.rel, memory("Local " + field, field))
        token = self.post(self.rel + "/access", dict(action="issue"))["token"]
        self.bearer(token, dict(QUERY, subject="rook"), 401)
        result = self.bearer(token, dict(QUERY, focus="trust"))
        self.assertEqual([x["value"] for x in result["reports"]], ["Local boundaries", "Local trust"])
        self.assertFalse(result["interpretations"])
        self.stop(self.proc)
        self.start()
        self.bearer(token, code=401)

    def test_both_lenses_no_feedback_and_withdrawal(self):
        for lens, ages, fields in [("enduring", (60, 20), ("trust", "comfort")),
                                   ("atmosphere", (2, 0), ("tension", "affection"))]:
            for text, age, field in zip(sorted(relationship.EXAMPLES[lens][0]), ages, fields):
                self.approve(self.rel, memory(text, field, age))
            card = self.request(self.a)["cards"][2]
            info = card["lenses"][lens]["understanding"]
            req = dict(field=lens, context=info["context"], revision=None)
            draft = self.post(self.rel + "/understand", req)
            self.post(self.rel + "/understand", req, 409)
            self.assertNotIn(lens, self.post(self.a + "/preview", QUERY)["interpretations"])
            self.post(self.rel + "/understand/" + str(draft["id"]), dict(action="approve"))
        token = self.post(self.rel + "/access", dict(action="issue"))["token"]
        result = self.bearer(token)
        self.assertEqual(set(result["interpretations"]), set(relationship.WINDOWS))
        self.assertEqual(result["reports"], [])
        self.assertNotIn("relieved", json.dumps(result))
        data = self.request(self.a)
        self.assertEqual(len(data["cards"][2]["history"]), 4)
        self.post(self.rel + "/withdraw/" + data["sources"][0]["grant_id"], {})
        self.assertEqual(list(self.bearer(token)["interpretations"]), ["enduring"])


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.root = storage.Store(self.path/"config", self.path/"data")
        self.root.start()
        self.sid = spaces.create(self.root, "rook")["id"]
        self.store = spaces.lookup(self.root, self.sid)
        with self.store.connection() as db:
            self.key = spaces.identify(db, spaces.Identity(**person()))["id"]

    def card(self, today=None):
        with self.store.connection() as db, patch.object(library, "now", return_value=today or day()):
            return understanding.attach(db, library.snapshot(db))["cards"][2]

    def add(self, text, age, field="trust", **kw):
        rid = spaces.remember(self.store, self.key, spaces.Memory(**memory(text, field, age)))["id"]
        prev = self.card()["versions"].get(field, 0)
        with self.store.connection() as db:
            library.edit(db, self.key, library.Edit(field=field, value=text, proposal=rid, previous=prev, **kw))

    def test_boundary_backfill_disputes_and_deduplication(self):
        for age in (14, 13, 0):
            self.add("Entry " + str(age), age)
        self.add("Entry 0", 0)
        self.add("Expired", 1, valid_until=day(1))
        self.add("Future", 1, valid_from=day(-5))
        now = self.card()["lenses"]
        self.assertNotIn("understanding", now["enduring"])
        self.assertEqual(len(now["atmosphere"]["current"]), 2)
        tomorrow = self.card(day(-1))["lenses"]
        self.assertNotIn("understanding", tomorrow["atmosphere"])
        self.assertIn("understanding", tomorrow["enduring"])
        self.add("Mixed", 1, disputed=True)
        self.assertTrue(self.card()["lenses"]["atmosphere"]["blocked"])
        self.assertNotIn("understanding", self.card()["lenses"]["atmosphere"])

    def test_storage_boundary_and_expired_reader(self):
        with self.store.connection() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO library(observer,subject,kind) VALUES('owl','kit','person')")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO changes(card,field,author,created) VALUES(?,'trust','owner','now')",
                           (self.key,))
            token = context.access(db, self.key, "issue")["token"]
        with patch.object(context, "now", return_value=day(-2)), self.assertRaises(Reject):
            context.read(self.root, "Bearer " + token, context.Query(**QUERY))

    def test_upgrade_does_not_assign_legacy_data(self):
        old = storage.Store(self.path/"old-c", self.path/"old-d")
        with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:9]):
            old.start()
            with old.connection() as db:
                key = library.ensure(db, library.NewCard(observer="rook", subject="rook", kind="soul"))
                db.execute("""INSERT INTO changes(card,field,value,author,created,recorded)
                            VALUES(?,'likes',?,'owner','2020-01-01','2020-01-01')""", (key, "Legacy"))
        old.start()
        self.assertFalse(spaces.registry(old))
        local = spaces.lookup(old, spaces.create(old, "rook")["id"])
        with old.connection() as db, local.connection() as fresh:
            self.assertIn("Legacy", json.dumps(library.snapshot(db)))
            self.assertNotIn("Legacy", json.dumps(library.snapshot(fresh)))
        verify(old)

    def test_restore_and_missing_or_swapped_store(self):
        self.add("Still there", 2)
        restored = storage.Store(self.path/"copy-config", self.path/"copy-data")
        shutil.copytree(self.root.config, restored.config)
        shutil.copytree(self.root.data, restored.data)
        verify(restored)
        spaces.recover(restored)
        copy = spaces.lookup(restored, self.sid)
        with copy.connection() as db:
            self.assertIn("Still there", json.dumps(library.snapshot(db)))
            db.execute("UPDATE steward SET agent='swapped'")
        with self.assertRaises(RuntimeError):
            verify(restored)
        copy.db.rename(copy.data/"missing.db")
        with self.assertRaises(sqlite3.Error):
            spaces.recover(restored)
        self.assertFalse(copy.db.exists())

    def test_hold_interpretation_until_resolved(self):
        for i, text in enumerate(sorted(relationship.EXAMPLES['enduring'][0])):
            self.add(text, 45+i)
        info = self.card()['lenses']['enduring']['understanding']
        req = understanding.Request(field='enduring', context=info['context'], revision=None)
        uid = understanding.run(self.store, self.key, req)['id']
        self.enterContext(patch.dict(os.environ, LLAMA_ORIGIN='http://example.invalid'))
        role = card_models.Role(provider='llama', model='paper')
        with self.store.connection() as db:
            understanding.review(db, self.key, uid, understanding.Review(action='approve'))
            card_models.configure(db, card_models.Configure(revision=card_models.settings(db)['revision'],
                                  roles=card_models.Pair(router=role,interpreter=role)))
            rev = card_models.settings(db)['revision']
            item, = reconsider.reviews(db, understanding.attach(db, library.snapshot(db)))
            self.assertIn('enduring', context.project(db, context.Query(**QUERY))['interpretations'])
        with patch.object(card_models, 'generate', side_effect=[
                json.dumps(dict(reading='Unclear.', citations=[1,2])),
                json.dumps(dict(verdict='insufficient', reason='Too broad.'))]):
            reconsider.run(self.store, self.key, uid, reconsider.Request(revision=rev, snapshot=item['snapshot']))
        with self.store.connection() as db:
            self.assertFalse(context.project(db, context.Query(**QUERY))['interpretations'])
            reconsider.resolve(db, self.key, uid, reconsider.Resolve(snapshot=item['snapshot'],action='keep'))
            self.assertIn('enduring', context.project(db, context.Query(**QUERY))['interpretations'])

    def test_live_shape_race_and_no_recursive_evidence(self):
        self.add("I could say no.", 28)
        self.add("I felt heard.", 31, "comfort")
        self.add("Current tension", 0, "tension")
        self.enterContext(patch.dict(os.environ, LLAMA_ORIGIN="http://llama.invalid"))
        role = card_models.Role(provider="llama", model="deep")
        with self.store.connection() as db:
            card_models.configure(db, card_models.Configure(revision=card_models.settings(db)["revision"],
                                  roles=card_models.Pair(router=role, interpreter=role)))
            rev = card_models.settings(db)["revision"]
        info = self.card()["lenses"]["enduring"]["understanding"]
        req = understanding.Request(field="enduring", context=info["context"], revision=rev)
        def generate(model, prompt, payload, schema):
            self.assertEqual(model, role)
            self.assertNotIn("Current tension", json.dumps(payload))
            self.assertNotIn("Old interpretation", json.dumps(payload))
            self.assertEqual(set(payload["facts"][0]), {"value", "number", "dimension", "experienced"})
            return json.dumps(dict(decision="suggest", hypothesis="Old interpretation",
                                   reason="Two experiences", citations=[1, 2]))
        with patch.object(card_models, "generate", side_effect=generate):
            uid = understanding.run(self.store, self.key, req)["id"]
        with self.store.connection() as db:
            understanding.review(db, self.key, uid, understanding.Review(action="approve"))
        def race(*args):
            self.add("New evidence", 40)
            return generate(*args)
        with patch.object(card_models, "generate", side_effect=race), self.assertRaises(Reject):
            understanding.run(self.store, self.key, req)
        self.assertNotIn("Old interpretation", json.dumps(self.card()))

    def test_withdrawing_later_counterexample_never_restores_old_approval(self):
        for lens in relationship.WINDOWS:
            age = 40 if lens == "enduring" else 1
            for index, value in enumerate(relationship.EXAMPLES[lens][0]):
                self.add(value, age + index)
            info = self.card()["lenses"][lens]["understanding"]
            req = understanding.Request(field=lens, context=info["context"], revision=None)
            uid = understanding.run(self.store, self.key, req)["id"]
            with self.store.connection() as db:
                understanding.review(db, self.key, uid, understanding.Review(action="approve"))
            self.assertIsNotNone(self.card()["lenses"][lens]["understanding"]["approved"])
            self.add("I was uneasy", age, "tension")
            with self.store.connection() as db:
                grant = library.sources(db)[0]["grant_id"]
                db.execute("DELETE FROM card_sources WHERE grant_id=?", (grant,))
            self.assertIsNone(self.card()["lenses"][lens]["understanding"]["approved"])
            with self.assertRaises(Reject):
                understanding.run(self.store, self.key, req)

    def test_tentative_and_repeated_readings_cannot_support_a_bond(self):
        self.add("One experience", 30)
        with self.store.connection() as db:
            grant = library.sources(db)[0]["grant_id"]
            rid = db.execute("""INSERT INTO readings(card,grant_id,started,model,state,field,value,basis)
                                VALUES(?,?,'2099','fixture','pending','comfort','Same event','observed')""",
                             (self.key, grant)).lastrowid
            library.edit(db, self.key, library.Edit(field="comfort", previous=0, proposal=rid, value="Same event"))
        self.add("Guess", 50, "affection")
        with self.store.connection() as db:
            db.execute("UPDATE readings SET basis='inferred' WHERE field='affection'")
            result = context.project(db, context.Query(**QUERY, focus="affection"))
            self.assertFalse(result["reports"])
        view = self.card()["lenses"]["enduring"]
        self.assertEqual(len(view["current"]), 1)
        self.assertNotIn("understanding", view)

    def test_atmosphere_expires_without_losing_history_or_promoting_to_bond(self):
        for age, text in zip((13, 2), relationship.EXAMPLES["atmosphere"][0]):
            self.add(text, age)
        info = self.card()["lenses"]["atmosphere"]["understanding"]
        req = understanding.Request(field="atmosphere", context=info["context"], revision=None)
        uid = understanding.run(self.store, self.key, req)["id"]
        with self.store.connection() as db:
            understanding.review(db, self.key, uid, understanding.Review(action="approve"))
        with patch.object(library, "now", return_value=day(-15)), self.store.connection() as db:
            self.assertFalse(context.project(db, context.Query(**QUERY))["interpretations"])
            self.assertEqual(len(library.snapshot(db)["cards"][2]["history"]), 2)
            with self.assertRaises(Reject):
                understanding.review(db, self.key, uid, understanding.Review(action="retire"))

    def test_first_person_prompt_and_same_day_evidence(self):
        self.add("A", 33)
        self.add("B", 33)
        self.assertNotIn("understanding", self.card()["lenses"]["enduring"])
        role = card_models.Role(provider="llama", model="local")
        reply = json.dumps(dict(field="trust", value="A", basis="observed", reason="Explicit."))
        with patch.object(card_models, "generate", return_value=reply) as call:
            interpret.interpret(role, "relationship", "A", self_report=True)
            self.assertIn("first person is the observer", call.call_args.args[1])

    def test_history_chronology_backfill_reverse_and_review(self):
        self.add("I invited them to see a rough draft.", 1)
        self.add("I kept my sketches private.", 88)
        view = self.card()["lenses"]["development"]
        self.assertEqual([g["experienced"] for g in view["current"]], [day(88), day(1)])
        req = understanding.Request(field="development", context=view["understanding"]["context"], revision=None)
        uid = understanding.run(self.store, self.key, req)["id"]
        with self.store.connection() as db:
            query = context.Query(**QUERY)
            self.assertFalse(context.project(db, query)["interpretations"])
            understanding.review(db, self.key, uid, understanding.Review(action="approve"))
            result = context.project(db, query)["interpretations"]["development"]
            self.assertEqual(result["citations"], [2, 1])
            self.assertNotIn("reason", result)
            db.execute("DELETE FROM card_sources WHERE grant_id=?", (library.sources(db)[0]["grant_id"],))
            self.assertFalse(context.project(db, query)["interpretations"])
        self.add("I kept my sketches private.", 0)
        reverse = self.card()["lenses"]["development"]["understanding"]
        self.assertIsNone(reverse["approved"])
        skipped = understanding.run(self.store, self.key, req.model_copy(update={"context": reverse["context"]}))
        self.assertEqual(skipped["state"], "skipped")

    def test_turning_point_is_not_a_pattern(self):
        text = next(iter(relationship.EXAMPLES["turning_point"][0]))
        self.add(text, 30, turning_point=True)
        lenses = self.card()["lenses"]
        self.assertEqual([k for k,v in lenses.items() if "understanding" in v], ["turning_point"])
        info = lenses["turning_point"]["understanding"]
        req = understanding.Request(field="turning_point", context=info["context"], revision=None)
        uid = understanding.run(self.store, self.key, req)["id"]
        with self.store.connection() as db:
            understanding.review(db, self.key, uid, understanding.Review(action="approve"))
            query = context.Query(**QUERY)
            self.assertEqual(context.project(db, query)["interpretations"]["turning_point"]["citations"], [1])
            fact = library.snapshot(db)["cards"][2]["history"][0]
            library.edit(db, self.key, library.Edit(field="trust", value=text, fact=fact["fact"],
                                                    previous=fact["id"], turning_point=False))
            self.assertFalse(context.project(db, query)["interpretations"])
        with self.assertRaises(Reject):
            understanding.run(self.store, self.key, req)

    def test_history_sample_and_endpoint_citations(self):
        for age in range(0, 100, 9):
            self.add(f"Moment {age}", age, turning_point=age == 45)
        v = self.card()["lenses"]["development"]
        self.assertEqual(len(v["current"]), 8)
        self.assertEqual(v["available"], 12)
        self.assertIn("Moment 45", [g["value"] for g in v["current"]])
        with self.store.connection() as db:
            _, _, groups, grants = understanding.scope(db, self.key, "development")
        role = card_models.Role(provider="llama", model="stub")
        for refs in ([1], [1, 2], [1, 1, 8], [1, 9], [1, 8]):
            raw = json.dumps(dict(decision="suggest", hypothesis="Example", reason="Why", citations=refs))
            with patch.object(card_models, "generate", return_value=raw) as call:
                if refs == [1, 8]:
                    understanding.suggest(role, "relationship", "development", groups, grants)
                    prompt, payload = call.call_args.args[1:3]
                    self.assertIn("Neither exaggerate nor dilute", prompt)
                    self.assertEqual(payload["facts"][0]["experienced"], day(99))
                    self.assertEqual(payload["facts"][-1]["experienced"], day())
                else:
                    with self.assertRaises(ValueError):
                        understanding.suggest(role, "relationship", "development", groups, grants)
        self.add("Unresolved", 51, disputed=True)
        self.assertTrue(self.card()["lenses"]["development"]["blocked"])

    def test_v10_mark_defaults_off(self):
        root = storage.Store(self.path/"c10", self.path/"d10")
        with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:10]):
            root.start()
            child = spaces.lookup(root, spaces.create(root, "june")["id"])
            with child.connection() as db:
                key = spaces.identify(db, spaces.Identity(**person()))["id"]
            rid = spaces.remember(child, key, spaces.Memory(**memory("Unmarked")))["id"]
            with child.connection() as db:
                db.execute("""INSERT INTO changes(card,field,value,author,created,reading,recorded)
                    VALUES(?,'trust','Unmarked','owner',?,?,?)""", (key, day(), rid, day()))
        root.start()
        spaces.recover(root)
        verify(root)
        with child.connection() as db:
            card = understanding.attach(db, library.snapshot(db))["cards"][2]
            self.assertFalse(card["history"][0]["turning_point"])
            self.assertFalse(card["lenses"]["turning_point"]["current"])

    def test_continuous_review_changes_only_on_new_evidence(self):
        def queue():
            with self.store.connection() as db:
                data = understanding.attach(db, library.snapshot(db))
                return understanding.cycle(db, data)
        self.assertFalse(queue())
        first = "I kept my sketches private."
        rid = spaces.remember(self.store, self.key, spaces.Memory(**memory(first, age=50)))["id"]
        self.assertEqual(queue(), [dict(stage="experience", card=self.key, reading=rid)])
        with self.store.connection() as db:
            library.edit(db, self.key, library.Edit(field="trust", value=first, previous=0, proposal=rid))
        self.assertFalse(queue())
        self.add("I invited them to see a rough draft.", 3)
        personal, develop = queue()
        self.assertEqual(personal["stage"], "personal")
        self.assertEqual(develop["stage"], "relationship")
        self.assertEqual(develop["field"], "development")
        req = understanding.Request(field="development", context=develop["context"], revision=None)
        uid = understanding.run(self.store, self.key, req)["id"]
        self.assertEqual(queue()[0]["stage"], "review")
        with self.store.connection() as db:
            understanding.review(db, self.key, uid, understanding.Review(action="dismiss"))
        self.assertEqual(queue(), [personal])
        self.add("I felt differently today.", 0)
        fresh = next(t for t in queue() if t["field"] == "development")
        self.assertNotEqual(fresh["context"], req.context)
        with self.assertRaises(Reject):
            understanding.run(self.store, self.key, req)

    def test_date_only_reversal_keeps_prompt_and_wording_fixed(self):
        from copy import deepcopy
        self.add("I hid my rough recordings.", 80)
        self.add("I played a rough recording for Kit.", 2)
        with self.store.connection() as db:
            _, _, forward, grants = understanding.scope(db, self.key, "development")
        backward = deepcopy(forward)
        backward[0]["experienced"], backward[1]["experienced"] = (
            forward[1]["experienced"], forward[0]["experienced"])
        role = card_models.Role(provider="openai", model="stub")
        skip = json.dumps(dict(decision="skip", hypothesis="none", reason="Fixture", citations=[]))
        with patch.object(card_models, "generate", return_value=skip) as call:
            for rows in (forward, backward):
                understanding.suggest(role, "relationship", "development", rows, grants)
            a, b = call.call_args_list
            self.assertEqual(a.args[1], b.args[1])
            self.assertEqual(a.args[1].count("Compare earlier and later"), 1)
            first, second = deepcopy(a.args[2]), deepcopy(b.args[2])
            days = [r.pop("experienced") for r in first["facts"]]
            reversed_days = [r.pop("experienced") for r in second["facts"]]
            self.assertNotEqual(days, reversed_days)
            self.assertEqual(days[::-1], reversed_days)
            self.assertEqual(first, second)

    def test_self_development_uses_only_soul_and_never_enters_reader(self):
        with self.store.connection() as db:
            soul = db.execute("SELECT id FROM library WHERE kind='soul'").fetchone()[0]
        self.add("This relationship wording is not self evidence.", 10)
        self.key = soul

        def snapshot():
            with self.store.connection() as db:
                data = understanding.attach(db, library.snapshot(db))
                return data["cards"][0], understanding.cycle(db, data)

        def add(text, age, field, **kw):
            rid = spaces.remember(self.store, soul, spaces.Memory(**memory(text, field, age)))["id"]
            prev = snapshot()[0]["versions"].get(field, 0)
            with self.store.connection() as db:
                library.edit(db, soul, library.Edit(field=field, value=text, proposal=rid, previous=prev, **kw))

        later = "I started checking rates as well."
        add(later, 2, "convictions")
        add("I counted only totals.", 100, "history")
        card, queue = snapshot()
        self.assertEqual(set(card["lenses"]), {"development", "turning_point"})
        self.assertEqual([t["stage"] for t in queue if t["card"] == soul], ["personal"])
        view = card["lenses"]["development"]
        self.assertEqual([g["value"] for g in view["current"]], ["I counted only totals.", later])
        req = understanding.Request(field="development", context=view["understanding"]["context"], revision=None)
        uid = understanding.run(self.store, soul, req)["id"]
        with self.store.connection() as db:
            understanding.review(db, soul, uid, understanding.Review(action="approve"))
            self.assertNotIn("rates", json.dumps(context.project(db, context.Query(**QUERY))))
        first = snapshot()[0]["lenses"]["development"]
        self.assertIsNotNone(first["understanding"]["approved"])
        self.assertEqual(first["current"], view["current"])
        add("Still undecided.", 1, "open_questions", disputed=True)
        self.assertTrue(snapshot()[0]["lenses"]["development"]["blocked"])
        with self.store.connection() as db:
            grant = library.sources(db)[0]["grant_id"]
            db.execute("DELETE FROM card_sources WHERE grant_id=?", (grant,))
        self.assertIsNone(snapshot()[0]["lenses"]["development"]["understanding"]["approved"])
        with self.assertRaises(Reject):
            understanding.run(self.store, soul, req)
        add("I felt startled when a rate reversed my ranking.", 0, "intellectual_influences", turning_point=True)
        info = snapshot()[0]["lenses"]["turning_point"]["understanding"]
        req = understanding.Request(field="turning_point", context=info["context"], revision=None)
        self.assertEqual(understanding.run(self.store, soul, req)["state"], "pending")

    def test_mock_host_and_cold_restore(self):
        from observatory import rehearsal
        shared = dict(agent="rook", sender="id123", conversation="thread1", channel="chat", provider="mock")
        binding = rehearsal.Binding(**shared, subject="kit", focuses=("mutual_influence",))
        turn = rehearsal.Envelope(**shared, audience=("id123",), purpose="private_reply", synthetic=True,
                                  chat_type="direct", consent=True, veto=False)
        field = "mutual_influence"
        self.add("Do not publish.", 11, "boundaries")
        self.add("Other dimension", 12, "comfort")
        self.add("I adopted this.", 1, field)
        with self.store.connection() as db:
            header = "Bearer " + context.access(db, self.key, "issue")["token"]

        def read(root=self.root, meta=turn, focus=field):
            return rehearsal.preview(root, binding, header, meta, focus)

        with patch.object(context, "read") as reader:
            for change in [dict(sender="kit"), dict(conversation="thread2"), dict(channel="other"),
                           dict(agent="owl"), dict(provider="other"), dict(audience=("id123","id124")),
                           dict(chat_type="group"), dict(purpose="training"), dict(synthetic=False),
                           dict(consent=False), dict(veto=True)]:
                with self.assertRaises(Reject):
                    read(meta=turn.model_copy(update=change))
            with self.assertRaises(Reject):
                read(focus="trust")
            reader.assert_not_called()
        self.assertEqual([r["value"] for r in read()["reports"]], ["Do not publish.", "I adopted this."])
        fact = self.card()["timeline"][field]["current"][0]["facts"][0]
        with self.store.connection() as db:
            library.edit(db, self.key, library.Edit(field=field, value="I tried this.", previous=fact["id"],
                                                    fact=fact["fact"]))
        self.assertEqual(read()["reports"][1]["value"], "I tried this.")
        with self.store.connection() as db:
            db.execute("DELETE FROM card_sources WHERE grant_id=?", (library.sources(db)[0]["grant_id"],))
        self.assertEqual([r["value"] for r in read()["reports"]], ["Do not publish."])
        restored = storage.Store(self.path/"new-config", self.path/"new-data")
        shutil.copytree(self.root.config, restored.config)
        shutil.copytree(self.root.data, restored.data)
        with self.store.connection() as db:
            context.access(db, self.key, "revoke")
        with self.assertRaises(Reject):
            read()
        verify(restored)
        spaces.recover(restored)
        with self.assertRaises(Reject):
            read(restored)
        with spaces.lookup(restored, self.sid).connection() as db:
            self.assertNotIn("I tried this.", json.dumps(library.snapshot(db)))

    def test_old_backup_is_not_proof_of_permission(self):
        from observatory.rehearsal import check_restore
        self.add("Later withdrawn", 12)
        stale = storage.Store(self.path/"old-config", self.path/"old-data")
        shutil.copytree(self.root.config, stale.config)
        shutil.copytree(self.root.data, stale.data)
        with self.store.connection() as db:
            grant = library.sources(db)[0]["grant_id"]
            db.execute("DELETE FROM card_sources WHERE grant_id=?", (grant,))
        ledger = {self.sid: {grant}}
        check_restore(self.root, ledger)
        verify(stale)
        spaces.recover(stale)
        for supplied in (ledger, None, {}):
            with self.assertRaises(Reject):
                check_restore(stale, supplied)
