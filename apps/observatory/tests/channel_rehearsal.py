"""Closed synthetic transport -> registered ingress -> embedded runner -> in-memory delivery."""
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


class PaperRecorder(Recorder):
    def do_POST(self):
        label = ("one", "two", "three")[len(self.server.calls)]
        self.server.response_id = "chatcmpl-" + label
        self.server.reply = "Fold-" + label
        super().do_POST()


def prepare(home, port):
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


def exercise(home, server, grant, mode):
    cfg = prepare(home, server.server_port)
    env = dict(PATH=os.environ["PATH"], HOME=str(home), OPENCLAW_STATE_DIR=str(home / "state"),
               OPENCLAW_CONFIG_PATH=str(cfg), OPENCLAW_ROOT=os.environ["OPENCLAW_ROOT"],
               OPENCLAW_LOG_DIR=str(home / "logs"), OBS_TOKEN=grant.token)
    result = subprocess.run(["node", "observatory/tests/channel-host.js", mode], env=env, cwd=home,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr.replace(grant.token, "[redacted]")[-1300:]
    events = [json.loads(s) for s in (home / "events").read_text().splitlines()]
    assert len(events) == 6 and len(server.calls) == 3, (len(events), len(server.calls))
    rows = [("kit", "kit", "direct", "owner-private", "Paper-heron"),
            ("fern", "fern", "direct", "conversation", "Paper-fox"),
            ("kit", "circle", "group", "conversation", "Paper-crane")]
    for i, (sender, chat, kind, audience, prompt) in enumerate(rows):
        for j, hook in enumerate([BUILD, REQUEST]):
            wanted = dict(hook=hook, audience=audience, bound=True, matches=mode == "matched" and i == 0,
                          sender=sender, chat=chat, type=kind, consistent=True, provenance=None)
            if j:
                wanted.update(owner=sender == "kit", source=None, streaming=True, storeDisabled=False)
            actual = events[2*i+j]
            assert actual == wanted, (actual, wanted)
        body = server.calls[i]
        assert prompt in body["messages"][-1]["content"]
        raw = json.dumps(body, ensure_ascii=False)
        for forbidden in ["Channel-canary", "Not-reviewed", "Other-subject", grant.token,
                          "Observatory ·", *(r[-1] for r in rows if r[-1] != prompt)]:
            assert forbidden not in raw, "Unexpected cross-scope content"
        print(f"Channel ({mode}): {sender} -> {chat}, {audience}, reply confirmed, no context")


def run(home, mode):
    home.mkdir(mode=0o700)
    stage = Stage(home / "cards")
    stage.add("Channel-canary")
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
                def control():
                    headers = {"Authorization": "Bearer " + stage.grant.token}
                    reply = client.post("http://fixture/synthetic/v1/read", json=handoff.SCOPE, headers=headers)
                    assert reply.status_code == 200 and reply.json()["cards"] == {"person": "Channel-canary"}

                control()
                exercise(home, server, stage.grant, mode)
                control()
                assert requests == ["/synthetic/v1/read"] * 2, "Unexpected reader traffic"
                print("Channel: two reader controls, zero turn reads; tamper, sender, route, policy and replay rejected")
        finally:
            stage.grant.revoke()
            uds.should_exit = True
            server.shutdown()
            for thread in threads:
                thread.join(3)


if __name__ == "__main__":
    root = Path(os.environ["PROBE_ROOT"])
    assert __debug__ and Path.home() == root and (root / "plugin/tests/channel-host.js").is_file()
    for variant in ("matched", "fresh"):
        run(root / ("channel-" + variant), variant)
