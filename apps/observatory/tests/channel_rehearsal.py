"""Closed synthetic transport -> registered ingress -> embedded runner -> in-memory delivery."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer

import httpx
import uvicorn

from authority_rehearsal import BUILD, REQUEST, memory_slot
from embedded_rehearsal import Recorder, configure
from observatory import handoff
from test_handoff import Stage


PREFERENCES = {"blue": "Channel-canary: prefer cobalt", "red": "Channel-canary: prefer crimson"}


class PaperRecorder(Recorder):
    def do_POST(self):
        label = ("one", "two", "three")[len(self.server.calls)]
        self.server.response_id = "chatcmpl-" + label
        self.server.reply = "Fold-" + label
        # A deterministic responder, blind to the active profile. Only the wire
        # request can change the answer. Hand the same bytes to the base recorder.
        raw = self.rfile.read(int(self.headers["content-length"]))
        body = json.loads(raw)
        for card in PREFERENCES.values():
            if f'person: "{card}"' in body["messages"][-1]["content"]:
                self.server.reply += ": " + card.split()[-1]
        original = self.rfile
        try:
            self.rfile = io.BytesIO(raw)
            super().do_POST()
        finally:
            self.rfile = original


def prepare(home, port, profile):
    configure(home, port)
    tests = home / "observatory/tests"
    (home / "observatory/index.js").write_text('export { default } from "./tests/channel-observer.js";\n')
    plugin = home / "invented"
    plugin.mkdir()
    shutil.copyfile(tests / "paper-channel.js", plugin / "index.js")
    (plugin / "package.json").write_text(json.dumps(dict(name="invented", version="0.0.1",
        type="module", openclaw=dict(extensions=["./index.js"]))))
    manifest = dict(id="invented", channels=["invented"],
                    configSchema=dict(type="object", properties={}, additionalProperties=False))
    (plugin / "openclaw.plugin.json").write_text(json.dumps(manifest))
    cfg = home / "state/openclaw.json"
    config = json.loads(cfg.read_text())
    config["models"]["providers"]["fixture-only"]["models"][0]["input"] = ["text"]
    if profile:
        config["models"]["providers"]["fixture-only"]["models"][0]["compat"] = {
            "supportsStore": True, "supportsTools": False}
        config["agents"]["defaults"]["models"]["fixture-only/no-inference"]["params"] = {
            "extraBody": {"store": False}}
    config["memory"]["search"]["enabled"] = True
    plugins = config["plugins"]
    memory_slot(home, plugins)
    plugins["allow"].append("invented")
    plugins["load"]["paths"].append(str(plugin))
    plugins["entries"]["invented"] = {"enabled": True}
    config["session"] = {"dmScope": "per-channel-peer"}
    config["commands"] = {"ownerAllowFrom": ["invented:kit"]}
    cfg.write_text(json.dumps(config))
    return cfg


def exercise(home, server, grant, mode, profile):
    cfg = prepare(home, server.server_port, profile)
    env = dict(PATH=os.environ["PATH"], HOME=str(home), OPENCLAW_STATE_DIR=str(home / "state"),
               OPENCLAW_CONFIG_PATH=str(cfg), OPENCLAW_ROOT=os.environ["OPENCLAW_ROOT"],
               OPENCLAW_LOG_DIR=str(home / "logs"), OBS_TOKEN=grant.token, PAPER_PROFILE=profile)
    result = subprocess.run(["node", "observatory/tests/channel-host.js", mode], env=env, cwd=home,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr.replace(grant.token, "[redacted]")[-1300:]
    events = [json.loads(s) for s in (home / "events").read_text().splitlines()]
    assert len(events) == 6 and len(server.calls) == 3, (len(events), len(server.calls))
    rows = [("kit", "kit", "direct", "owner-private", "Paper-heron"),
            ("fern", "fern", "direct", "conversation", "Paper-fox"),
            ("kit", "circle", "group", "conversation", "Paper-crane")]
    lookup = profile in PREFERENCES or profile == "withdrawn"
    for i, (sender, chat, kind, audience, prompt) in enumerate(rows):
        for j, hook in enumerate([BUILD, REQUEST]):
            wanted = dict(hook=hook, reads=int(lookup and i == 0 and j == 1),
                          audience=audience, bound=True, matches=mode == "matched" and i == 0,
                          sender=sender, chat=chat, type=kind, consistent=True, provenance=None)
            if j:
                marked = profile and profile != "unmarked" and i < 2
                wanted.update(owner=sender == "kit", source="external_user" if marked else None,
                              streaming=True, storeDisabled=bool(profile and profile != "no-policy"))
            actual = events[2*i+j]
            assert actual == wanted, (actual, wanted)
        body = server.calls[i]
        assert prompt in body["messages"][-1]["content"]
        raw = json.dumps(body, ensure_ascii=False)
        expected = PREFERENCES.get(profile) if i == 0 else None
        if profile and profile != "no-policy":
            assert body.get("store") is False and "tools" not in body and "tool_choice" not in body
        else:
            assert "store" not in body
        assert raw.count("Observatory ·") == raw.count("Channel-canary") == int(bool(expected))
        if expected:
            assert expected in body["messages"][-1]["content"]
            retained = [str(f.relative_to(home)) for root in ("logs", "state", "workspace")
                        for f in (home / root).rglob("*") if f.is_file() and not f.is_symlink()
                        and b"Channel-canary: prefer" in f.read_bytes()]
            assert not retained, "Literal card marker in runtime files"
        for forbidden in ["Not-reviewed", "Other-subject", grant.token, "paperSignature",
                          *(r[-1] for r in rows if r[-1] != prompt)]:
            assert forbidden not in raw, "Unexpected cross-scope content"
        print(f"Channel ({profile or mode}): {sender} -> {chat}, {audience}, reply confirmed, card={bool(expected)}")
    return int(lookup)


def run(home, mode, profile=""):
    home.mkdir(mode=0o700)
    stage = Stage(home / "cards")
    card = PREFERENCES.get(profile, PREFERENCES["blue"])
    rid = stage.add(card)
    app = handoff.reader(stage.grant)
    requests = []

    @app.middleware("http")
    async def count(request, call_next):
        requests.append(request.url.path)
        return await call_next(request)

    socket = str(home / "reader.sock")
    uds = uvicorn.Server(uvicorn.Config(app, uds=socket, access_log=False, log_level="error", lifespan="off"))
    with ThreadingHTTPServer(("127.0.0.1", 0), PaperRecorder) as server:
        server.calls = []
        threads = [threading.Thread(target=f, daemon=True) for f in (uds.run, server.serve_forever)]
        for thread in threads:
            thread.start()
        try:
            end = time.monotonic() + 5
            while not uds.started:
                assert time.monotonic() < end and threads[0].is_alive()
                time.sleep(.01)
            with httpx.Client(transport=httpx.HTTPTransport(uds=socket), trust_env=False) as client:
                def control(expected):
                    headers = {"Authorization": "Bearer " + stage.grant.token}
                    reply = client.post("http://fixture/synthetic/v1/read", json=handoff.SCOPE, headers=headers)
                    assert reply.status_code == 200 and reply.json()["cards"] == expected

                control({"person": card})
                if profile == "withdrawn":
                    stage.withdraw(rid)
                count = exercise(home, server, stage.grant, mode, profile)
                control({} if profile == "withdrawn" else {"person": card})
                assert requests == ["/synthetic/v1/read"] * (2 + count), "Unexpected reader traffic"
                print(f"Channel: two reader controls, {count} turn reads; tamper, sender, route, policy and replay rejected")
        finally:
            stage.grant.revoke()
            uds.should_exit = True
            server.shutdown()
            for thread in threads:
                thread.join(3)


if __name__ == "__main__":
    root = Path(os.environ["PROBE_ROOT"])
    assert __debug__ and Path.home() == root and (root / "plugin/tests/channel-host.js").is_file()
    if os.environ.get("TEST_SIGNED_TURN") == "1":
        for variant in ("blue", "red", "unmarked", "no-policy", "unbound", "wrong-proof", "withdrawn"):
            run(root / ("channel-" + variant), "fresh" if variant == "unbound" else "matched", variant)
    else:
        for variant in ("matched", "fresh"):
            run(root / ("channel-" + variant), variant)
