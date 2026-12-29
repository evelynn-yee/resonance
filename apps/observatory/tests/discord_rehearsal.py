"""Fictional Discord messages through OpenClaw's inbound SDK and the packaged identity adapter."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from http.server import ThreadingHTTPServer

import uvicorn

from channel_rehearsal import prepare
from embedded_rehearsal import Recorder
from observatory import identities, identity_reader, spaces, storage
from linked_fixture import UNIFIED, CARDS, LINKED, MODE, ProbeReader, insert, serve


class Stub(Recorder):
    def do_POST(self):
        index = len(self.server.calls)
        self.server.response_id = f"chatcmpl-test-{index}"
        self.server.reply = f"Fold-{index}"
        super().do_POST()


class Probe(identity_reader.IdentityGrant):
    def project(self, query):
        result = super().project(query)
        self.results.append((query, result))
        return result


def exercise(home, server):
    cfg = prepare(home, server.server_port, "")
    shutil.copyfile(home.parent / "plugin/index.js", home / "observatory/index.js")
    (home / "invented/index.js").write_text('export { default } from "../observatory/tests/discord-ingress.js";\n')
    config = json.loads(cfg.read_text())
    config["plugins"]["entries"]["observatory"]["config"] = dict(
        mode=MODE, instance="studio", discord="direct-and-guild")
    config["commands"] = {"ownerAllowFrom": ["discord:111111111111111111"]}
    cfg.write_text(json.dumps(config))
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
    shared = identities.resolve(root, identities.Conversation(observer=observer, sender=profile)).public()
    if LINKED:
        insert(root, sid, 'local-kit')
    grant = ProbeReader(root) if LINKED else Probe(root, "openclaw", "studio", human_sources={("discord", "studio")})
    grant.results = []
    sock = str(home / "reader.sock")
    uds = uvicorn.Server(uvicorn.Config(serve(grant), uds=sock, access_log=False,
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
                   OPENCLAW_LOG_DIR=str(home / "logs"), OBSERVATORY_REHEARSAL_TOKEN=grant.token,
                   OBSERVATORY_REHEARSAL_SOCKET=sock)
        if LINKED:
            env.update(OBSERVATORY_LINK_TOKEN=grant.token, OBSERVATORY_LINK_SOCKET=sock)
        res = subprocess.run(["node", "observatory/tests/channel-host.js", "discord"], env=env, cwd=home,
                             capture_output=True, text=True, timeout=70)
        assert res.returncode == 0, res.stderr.replace(grant.token, "[redacted]")[-1000:]
        assert len(grant.results) == 3 and len(server.calls) == 4, (len(grant.results), len(server.calls))
        for (request, result), sender in zip(grant.results, [kit, kit, fern], strict=True):
            if UNIFIED:
                assert 'Paper bird?' in request.pop('cue')
                request.pop('mentionCue',None)
                assert bool(result['memories']) == (sender == kit)
            if CARDS:
                assert request == dict(observer=observer, sender=sender)
                assert bool(result['cards']) == (sender == kit)
                continue
            if LINKED:
                assert 'Paper bird?' in request.pop('cue')
                assert bool(result['facts']) == (sender == kit)
                assert request == dict(observer=observer, sender=sender)
                continue
            assert request == dict(observer=observer, sender=sender)
            assert result["match"] == (shared if sender == kit else None)
        if LINKED:
            for i, call in enumerate(server.calls):
                if UNIFIED:
                    assert ('amber paper cranes' in json.dumps(call)) == (i < 2)
                for word in (['amber candor', 'amber terrariums', 'amber mutual candor is possible'] if CARDS else ['paper lapwing']):
                    assert (word in json.dumps(call)) == (i < 2), i
            print('Linked Discord DM + guild: one request per human; no card for stranger or bot')
        for marker in (grant.token, 'never-leak' if LINKED else "Observatory ·", "local-rook", "local-kit", "profile-A"):
            assert marker not in json.dumps(server.calls, ensure_ascii=False)
        if not LINKED: print("Discord SDK: DM and guild match WebChat contact; same-name stranger unlinked; bot skipped; no cards")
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
