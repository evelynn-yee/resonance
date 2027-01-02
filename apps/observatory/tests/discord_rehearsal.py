"""Fictional Discord messages through OpenClaw's inbound SDK and the notebook adapter."""
import json
import os
from pathlib import Path
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer

import uvicorn

from authority_rehearsal import memory_slot
from embedded_rehearsal import Recorder, configure
from observatory import identities, linked, spaces, storage
from linked_fixture import ProbeReader
from test_unified_recall import seed_unified


class Stub(Recorder):
    def do_POST(self):
        index = len(self.server.calls)
        self.server.response_id = f"chatcmpl-test-{index}"
        self.server.reply = f"Fold-{index}"
        super().do_POST()


def prepare(home, port):
    configure(home, port)
    plugin = home / "invented"
    plugin.mkdir()
    (plugin / "index.js").write_text('export { default } from "../observatory/tests/discord-ingress.js";\n')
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
    plugins["entries"]["observatory"]["config"]["discord"] = "direct-and-guild"
    config["commands"] = {"ownerAllowFrom": ["discord:111111111111111111"]}
    cfg.write_text(json.dumps(config))
    return cfg


def exercise(home, server):
    cfg = prepare(home, server.server_port)
    root = storage.Store(home / "config", home / "cards")
    root.start()
    sid = spaces.create(root, "local-rook")["id"]
    with spaces.lookup(root, sid).connection() as db:
        spaces.identify(db, spaces.Identity(subject="local-kit", label="Finch", previous=0))
    observer = dict(harness="openclaw", instance="studio", kind="agent", external_id="rook")
    profile = dict(observer, kind="human", external_id="profile-A")
    kit = dict(profile, harness="discord", external_id="111111111111111111")
    fern = dict(kit, external_id="222222222222222222")
    for account, subject in ((observer, "local-rook"), (profile, "local-kit"), (kit, "local-kit")):
        identities.link(root, sid, identities.Link(subject=subject, account=account))
    web = identities.Conversation(observer=observer, sender=profile)
    discord = identities.Conversation(observer=observer, sender=kit)
    assert identities.resolve(root, web).public() == identities.resolve(root, discord).public()
    seed_unified(spaces.lookup(root, sid), 'local-kit')
    grant = ProbeReader(root)
    sock = str(home / "reader.sock")
    uds = uvicorn.Server(uvicorn.Config(linked.reader(grant), uds=sock, access_log=False,
                                        log_level="error", lifespan="off"))
    worker = threading.Thread(target=uds.run, daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + 5
        while not uds.started:
            assert worker.is_alive() and time.monotonic() < deadline
            time.sleep(.01)
        env = dict(PATH=os.environ["PATH"], HOME=str(home), OPENCLAW_STATE_DIR=str(home / "state"),
                   OPENCLAW_CONFIG_PATH=str(cfg), OPENCLAW_ROOT=os.environ["OPENCLAW_ROOT"],
                   OPENCLAW_LOG_DIR=str(home / "logs"), OBSERVATORY_LINK_TOKEN=grant.token,
                   OBSERVATORY_LINK_SOCKET=sock)
        res = subprocess.run(["node", "observatory/tests/channel-host.js"], env=env, cwd=home,
                             capture_output=True, text=True, timeout=70)
        assert res.returncode == 0, res.stderr.replace(grant.token, "[redacted]")[-1000:]
        assert len(grant.results) == 3 and len(server.calls) == 4, (len(grant.results), len(server.calls))
        for (request, result), sender in zip(grant.results, [kit, kit, fern], strict=True):
            assert 'Paper bird?' in request.pop('cue')
            request.pop('mentionCue', None)
            assert bool(result['memories']) == (sender == kit)
            assert bool(result['cards']) == (sender == kit)
            assert request == dict(observer=observer, sender=sender)
        for i, call in enumerate(server.calls):
            wire = json.dumps(call)
            for word in ['amber paper cranes', 'amber candor', 'amber terrariums', 'amber mutual candor is possible']:
                assert (word in wire) == (i < 2), i
        print('Unified Discord DM + guild: one request per human; no context for stranger or bot')
        for marker in (grant.token, 'never-leak', "local-rook", "local-kit", "profile-A"):
            assert marker not in json.dumps(server.calls, ensure_ascii=False)
    finally:
        grant.token = None
        uds.should_exit = True
        worker.join(3)
        assert not worker.is_alive()


if __name__ == "__main__":
    home = Path.home()
    assert __debug__ and home.parent == Path(os.environ["PROBE_ROOT"]) and not any(home.iterdir())
    with ThreadingHTTPServer(("127.0.0.1", 0), Stub) as server:
        server.calls = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            exercise(home, server)
        finally:
            server.shutdown()
            thread.join(3)
