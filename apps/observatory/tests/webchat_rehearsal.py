"""Opt-in protocol test. Disposable Gateway, synthetic principals, optional unified recall."""
import json
import os
from pathlib import Path
import secrets
import re

import uvicorn

from observatory import identities, identity_reader, spaces, storage
from linked_fixture import UNIFIED, MODE, ProbeReader, serve
import signal
import socket
import subprocess
import threading
import time
from http.client import HTTPConnection, HTTPException
from http.server import ThreadingHTTPServer

from authority_rehearsal import memory_slot
from embedded_rehearsal import Recorder, configure


EPISODES = os.getenv('TEST_EPISODES') == '1'
COEXIST = os.getenv('TEST_MEMORY_HOST') == '1'


class WebRecorder(Recorder):
    def do_POST(self):
        index = len(self.server.calls)
        self.server.response_id = f"chatcmpl-paper-{index}"
        self.server.reply = f"Fold-{index}"
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.server.calls.append(body)
        last = body["messages"][-1]
        if (last["role"] == "user" and "Relay paper now." in last["content"] and
                not body["messages"][0]["content"].startswith("Generate a concise session title")):
            args = dict(agentId="owl", message="Agent paper.", timeoutSeconds=8)
            call = dict(index=0, id="call_paper", type="function",
                        function=dict(name="sessions_send", arguments=json.dumps(args)))
            self.stream([({"role": "assistant", "tool_calls": [call]}, None), ({}, "tool_calls")])
        else:
            self.stream([({"role": "assistant", "content": self.server.reply}, None), ({}, "stop")])


def accounts(home):
    root = storage.Store(home / "config", home / "cards")
    root.start()
    for agent, sender, kind, subject in (("rook", "gateway-owner", "human", "kit"),
                                          ("owl", "rook", "agent", "corvid")):
        sid = spaces.create(root, "local-" + agent)["id"]
        with spaces.lookup(root, sid).connection() as db:
            spaces.identify(db, spaces.Identity(subject=subject, label=subject, previous=0))
        for local, key, role in (("local-" + agent, agent, "agent"), (subject, sender, kind)):
            account = identities.Account(harness="openclaw", instance="studio", kind=role, external_id=key)
            identities.link(root, sid, identities.Link(subject=local, account=account))
        if UNIFIED:
            from test_unified_recall import seed_unified
            store = spaces.lookup(root, sid)
            seed_unified(store, subject)
            with store.connection() as db:
                db.execute('UPDATE notebook SET capture=1,episodes=?',(EPISODES,))
    if UNIFIED:
        return ProbeReader(root)
    return identity_reader.IdentityGrant(root, "openclaw", "studio")


def prepare(home, recorder_port):
    configure(home, recorder_port)
    (home / "observatory/adapter.js").write_bytes((home.parent / "plugin/index.js").read_bytes())
    (home / "observatory/index.js").write_text('export { default } from "./tests/webchat-observer.js";\n')
    cfg = home / "state/openclaw.json"
    config = json.loads(cfg.read_text())
    if COEXIST:
        assert EPISODES and UNIFIED
        plugins = config['plugins']
        plugins['allow'] += ['memory-core', 'active-memory', 'lossless-claw']
        plugins['load']['paths'].append(os.environ['LOSSLESS_ROOT'])
        plugins['slots'] = dict(memory='memory-core', contextEngine='lossless-claw')
        plugins['entries']['active-memory'] = dict(enabled=True, config=dict(
            enabled=True, agents=['rook'], mode='escalate', toolsAllow=['memory_search']))
        plugins['entries']['lossless-claw'] = dict(enabled=True,config=dict(databasePath=str(home/'history.sqlite')))
        config['memory']['search'].update(provider='none', fallback='none')
    else:
        memory_slot(home, config["plugins"])
    config["memory"]["search"]["enabled"] = True
    config["agents"]["defaults"]["heartbeat"] = {"every": "0m"}
    config["plugins"]["entries"]["observatory"]["config"] = dict(mode=MODE, instance="studio")
    if UNIFIED:
        config['plugins']['entries']['observatory']['config']['capture'] = True
        if EPISODES:
            config['plugins']['entries']['observatory']['config']['episodes'] = True
        config['hooks'] = {'internal': {'enabled': True}}
        config["agents"]["entries"]["rook"]["workspace"] = str(home / "workspace")
        config['plugins']['entries']['observatory']['config']['reviewedProfile'] = dict(
            agentId='rook', directives=['Prefer blue paper for the kite.', 'Prefer the missing directive.'])
        (home/'workspace/USER.md').write_text('Prefer blue paper for the kite.\nNever discuss paper projects in groups.\n')
    (home / "owlspace").mkdir()
    config["agents"]["entries"]["owl"] = {"workspace": str(home / "owlspace")}
    config["tools"] = {"allow": ["session_status", "sessions_send"],
                       "agentToAgent": {"enabled": True, "allow": ["rook", "owl"]}}
    if COEXIST:
        config['tools']['allow'].extend(['memory_search','memory_get'])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    users = [secrets.token_hex(16) + "@example.invalid" for _ in range(2)]
    proxy = dict(userHeader="x-paper-user", requiredHeaders=["x-forwarded-proto", "x-forwarded-host"],
                 allowUsers=users, allowLoopback=True)
    auth = dict(mode="trusted-proxy", trustedProxy=proxy, password=secrets.token_urlsafe(36),
                identityScopes={u: ["operator.read", "operator.write"] for u in users})
    gateway = dict(mode="local", bind="loopback", port=port, trustedProxies=["127.0.0.1"], auth=auth,
                   controlUi=dict(allowedOrigins=[f"http://127.0.0.1:{port}"]))
    config.update(gateway=gateway, update=dict(checkOnStart=False), browser=dict(enabled=False),
                  cron=dict(enabled=True), discovery=dict(mdns=dict(mode="off")),
                  logging=dict(file=str(home / "logs/gateway.log")))
    cfg.chmod(0o600)
    cfg.write_text(json.dumps(config))
    return cfg


def exercise(home, server, grant):
    sdk = Path(os.environ["OPENCLAW_ROOT"])
    cfg = prepare(home, server.server_port)
    (home / "tmp").mkdir(mode=0o700)
    env = dict(PATH=os.environ["PATH"], HOME=str(home), TMPDIR=str(home / "tmp"),
               OPENCLAW_CONFIG_PATH=str(cfg), OPENCLAW_STATE_DIR=str(home / "state"),
               OPENCLAW_ROOT=str(sdk), OPENCLAW_LOG_DIR=str(home / "logs"), OPENCLAW_NO_RESPAWN="1",
               OPENCLAW_DISABLE_BONJOUR="1", OPENCLAW_NO_AUTO_UPDATE="1")
    env.update(OBSERVATORY_REHEARSAL_SOCKET=str(home / "identity.sock"), OBSERVATORY_REHEARSAL_TOKEN=grant.token)
    if UNIFIED:
        env.update(OBSERVATORY_LINK_SOCKET=str(home / "identity.sock"), OBSERVATORY_LINK_TOKEN=grant.token,
                   OBSERVATORY_CAPTURE_SOCKET=str(home/'capture.sock'), OBSERVATORY_CAPTURE_TOKEN=write_token)
    log = home / "gateway-output"
    with log.open("w") as out:
        gateway = subprocess.Popen(["node", str(sdk / "openclaw.mjs"), "gateway", "run"], cwd=home,
                                   env=env, stdout=out, stderr=out, start_new_session=True)
        try:
            end = time.monotonic() + 45
            port = json.loads(cfg.read_text())["gateway"]["port"]
            while gateway.poll() is None and time.monotonic() < end:
                conn = HTTPConnection("127.0.0.1", port, timeout=1)
                try:
                    conn.request("GET", "/readyz")
                    if conn.getresponse().status == 200:
                        break
                except (OSError, HTTPException):
                    pass
                finally:
                    conn.close()
                time.sleep(.25)
            else:
                raise AssertionError("Disposable Gateway did not become ready")
            if COEXIST:
                env['TEST_MEMORY_HOST'] = '1'
            client = subprocess.run(["node", "observatory/tests/webchat-client.js"], cwd=home, env=env,
                                    capture_output=True, text=True, timeout=100)
            if client.returncode:
                # Keep authenticated frames, generated profiles and server logs in scratch only.
                frames = [s.split("webchat-client.js:")[-1].split(")")[0] for s in client.stderr.splitlines()
                          if "webchat-client.js:" in s and s.strip().startswith("at ")]
                failed = re.findall(r"Error: RPC ([a-z.]+): ([A-Z_]{1,48})", client.stderr)
                raise AssertionError(f"WebChat fixture failed at client lines {frames[:3]}, RPC {failed[:1]}")
            print(client.stdout.strip())
        finally:
            if gateway.poll() is None:
                os.killpg(gateway.pid, signal.SIGTERM)
                try:
                    gateway.wait(12)
                except subprocess.TimeoutExpired:
                    os.killpg(gateway.pid, signal.SIGKILL)
                    gateway.wait()
                    raise AssertionError("Disposable Gateway needed forced shutdown") from None
    assert "shutdown] completed cleanly" in log.read_text()
    if COEXIST:
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect((home/'history.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute('SELECT count(*) FROM messages').fetchone()[0] > 0
            assert not db.execute("SELECT 1 FROM messages WHERE instr(content,'Observatory ·') OR instr(content,'amber candor')").fetchone()
        assert all(q['cue'] in ('Paper bird?', 'Relay paper now.', 'Agent paper.') for q,_ in grant.results)
        assert (home/'workspace/USER.md').read_text() == 'Prefer blue paper for the kite.\nNever discuss paper projects in groups.\n'
    titles = followups = 0
    for body in server.calls:
        assert body["model"] == "no-inference" and "store" not in body
        if not UNIFIED or body["messages"][0]["content"].startswith("Generate a concise session title"):
            assert "Observatory ·" not in json.dumps(body, ensure_ascii=False)
        if body["messages"][0]["content"].startswith("Generate a concise session title"):
            titles += 1
        elif body["messages"][-1]["role"] == "tool":
            assert "Fold-" in body["messages"][-1]["content"]
            followups += 1
        else:
            assert any(t in body["messages"][-1]["content"] for t in ("Paper bird?", "Relay paper now.", "Agent paper."))
        assert not any(t in json.dumps(body) for t in (grant.token, "local-rook", "local-owl", "corvid"))
    assert len(server.calls) - titles == 8 and followups == 1, "Unexpected turn count"
    if UNIFIED:
        assert all('cue' in q for q,_ in grant.results)
        for space in spaces.registry(grant.root):
            with spaces.lookup(grant.root,space['id']).connection() as db:
                messages = [r[0] for r in db.execute("SELECT source FROM experiences WHERE state='pending'")]
                if EPISODES:
                    turns = [tuple(r) for r in db.execute('SELECT source,reply FROM exchanges JOIN experiences USING(event)')]
                    assert len(turns) == len(messages) and all(re.fullmatch(r'Fold-\d+',a) for _,a in turns)
                    if space['agent']=='local-rook':
                        index = next(i for i,b in enumerate(server.calls) if b['messages'][-1]['role']=='tool')
                        assert ('Relay paper now.',f'Fold-{index}') in turns, ('No tool-continuation reply',len(turns))
                        print('Episodes: captured the actual final reply, not the peer or tool result')
            assert sorted(messages) == (['Paper bird?', 'Relay paper now.'] if space['agent']=='local-rook' else []), (space['agent'],len(messages),[len(t) for t in messages])
        print('Unified: only the two successful linked human messages captured, no echoes or tool duplicates')
        assert [bool(r['cards']) for _, r in grant.results] == [False, False, True, True, True, True], len(grant.results)
        wires = [json.dumps(b, ensure_ascii=False) for b in server.calls]
        if EPISODES:
            # A queued, ungrouped episode may be a correction. Do not show
            # the speaker's older views again, including on a continuation.
            for query, result in grant.results:
                if query['cue'] == 'Relay paper now.':
                    assert result['cards']['soul'] and not result['cards']['person']
                    assert not result['cards']['relationship'] and not result['memories']
        assert all('never-leak' not in w for w in wires)
        assert sum('Observatory · current cards' in w for w in wires) == 4
        for tag, count in [('amber', 3), ('indigo', 1)]:
            selected = [(b, w) for b, w in zip(server.calls, wires) if tag + ' candor' in w]
            assert len(selected) == count
            for body, wire in selected:
                assert wire.count('Observatory · current cards') == 1
                user = next(m['content'] for m in reversed(body['messages']) if m['role'] == 'user')
                assert (tag == 'indigo') == ('Agent paper.' in user)
                assert tag + ' candor' in user
                # A queued human-only report holds Person, not Relationship.
                # An ungrouped exchange can change both partner views.
                pending = tag == 'amber' and 'Relay paper now.' in user
                assert wire.count(tag + ' candor') == 1
                assert user.count('Soul — Who you are') == 1
                assert user.count('Person — Who they are') == int(not pending)
                assert user.count('Relationship — Who you are together') == int(not (pending and EPISODES))
                for value in ['paper cranes', 'terrariums']:
                    assert wire.count(tag + ' ' + value) == int(not pending)
                assert wire.count(tag + ' mutual candor is possible') == int(not (pending and EPISODES))
                if tag == 'amber':
                    assert 'Prefer blue paper for the kite.' in wire
                    if COEXIST:
                        assert user.count('<active_memory_plugin>') == 1
                        assert 'intentionally skipped deep recall' in user

        assert any('amber candor' in w and b['messages'][-1]['role'] == 'tool' for b, w in zip(server.calls, wires))
        assert all('Never discuss paper projects in groups.' not in wire for wire in wires), 'Unreviewed line reached model'
        assert all('Prefer the missing directive.' not in wire for wire in wires), 'Stale approval reached model'
        assert 'Never discuss' in (home/'workspace/USER.md').read_text()
        if COEXIST:
            print('M14 embedded: built-in memory, Active Memory skip, Lossless, exact original, episode hold and tool replay passed')
        print('Bootstrap profile: reviewed line only on wire; source unchanged')
        print('Unified WebChat: owner and peer perspectives, original user on tool follow-up; no titles or cron')
        return
    print(f"WebChat: 7 turns, one tool follow-up, {titles} title requests; no cards, clean shutdown")


if __name__ == "__main__":
    home = Path.home()
    assert __debug__ and home.parent == Path(os.environ["PROBE_ROOT"]) and not any(home.iterdir())
    grant = accounts(home)
    if UNIFIED:
        from observatory import learning, private_reader
        write_token = secrets.token_hex(32)
        writer = learning.Capture(grant.root,'studio',write_token,[r['id'] for r in spaces.registry(grant.root)],'synthetic',episode_mode=EPISODES)
        receiver = uvicorn.Server(uvicorn.Config(private_reader.private_reader(writer,'/local/v1/observe',16384),
                                  uds=str(home/'capture.sock'),access_log=False,log_level='error',lifespan='off'))
        collector = threading.Thread(target=receiver.run,daemon=True)
        collector.start()
    uds = uvicorn.Server(uvicorn.Config(serve(grant), uds=str(home / "identity.sock"),
                                        access_log=False, log_level="error", lifespan="off"))
    worker = threading.Thread(target=uds.run, daemon=True)
    worker.start()
    deadline = time.monotonic() + 5
    while not uds.started:
        assert worker.is_alive() and time.monotonic() < deadline
        time.sleep(.01)
    with ThreadingHTTPServer(("127.0.0.1", 0), WebRecorder) as server:
        server.calls = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            exercise(home, server, grant)
        finally:
            if UNIFIED:
                receiver.should_exit=True
                collector.join(3)
                assert not collector.is_alive()
            grant.token = None
            uds.should_exit = True
            worker.join(3)
            assert not worker.is_alive()
            server.shutdown()
            thread.join(3)
