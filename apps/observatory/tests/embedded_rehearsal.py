"""Disposable OpenClaw CLI, real SQLite space, private UDS and loopback model stub."""
import json
import os
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import uvicorn

from observatory import handoff
from test_handoff import Stage


class Recorder(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        self.server.calls.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
        self.stream([({"role": "assistant", "content": self.server.reply}, None), ({}, "stop")])

    def stream(self, parts):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for delta, finish in parts:
            chunk = dict(id=self.server.response_id, object="chat.completion.chunk", created=1234567890,
                         model="no-inference", choices=[dict(index=0, delta=delta, finish_reason=finish)])
            self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


def configure(home, port):
    plugin = home / "observatory"
    shutil.copytree(home.parent / "plugin", plugin)
    (plugin / "index.js").write_text('export { default } from "./tests/embedded.js";\n')
    (home / "state").mkdir()
    (home / "workspace").mkdir()
    model = "fixture-only/no-inference"
    config = {
        "meta": {"lastTouchedVersion": "2026.12.14"}, "memory": {"search": {"enabled": False}},
        "agents": {"entries": {"rook": {}}, "defaults": {
            "workspace": str(home / "workspace"), "skipBootstrap": True, "model": {"primary": model},
            "modelPolicy": {"allow": [model]}, "models": {model: {"agentRuntime": {"id": "openclaw"}}}}},
        "models": {"mode": "replace", "providers": {"fixture-only": {
            "api": "openai-completions", "baseUrl": f"http://127.0.0.1:{port}/v1", "apiKey": "dummy",
            "models": [{"id": "no-inference", "name": "Recorder", "contextWindow": 65536, "maxTokens": 1024}]}}},
        "tools": {"deny": ["*"]},
        "plugins": {"allow": ["observatory", "openai"], "load": {"paths": [str(plugin)]}, "entries": {
            "observatory": {"enabled": True, "hooks": {"allowConversationAccess": True,
                "allowPromptModification": True, "allowModelRequest": True}, "config": {"mode": "synthetic"}}}},
    }
    (home / "state/openclaw.json").write_text(json.dumps(config))


FIRST, NEXT = "Lapis-canary", "Saffron-canary"


def run(home, server, stage):
    configure(home, server.server_port)
    token = stage.grant.token
    server.calls = []

    def send(case, expected=None):
        server.response_id = "chatcmpl-" + case
        server.reply = "Canary-reply " + case
        trace = home / "events"
        trace.write_text("")
        prompt = f"Paper studio {case} visible-canary?"
        env = dict(PATH=os.environ["PATH"], HOME=str(home), OPENCLAW_STATE_DIR=str(home / "state"),
                   OPENCLAW_CONFIG_PATH=str(home / "state/openclaw.json"), OPENCLAW_NO_RESPAWN="1",
                   OPENCLAW_LOG_DIR=str(home / "logs"), OBS_CASE=case, OBS_TOKEN=token)
        cmd = ["node", str(Path(os.environ["OPENCLAW_ROOT"]) / "openclaw.mjs"), "agent", "--local",
               "--agent", "rook", "--session-key", handoff.SCOPE["sessionKey"], "--session-id",
               handoff.SCOPE["sessionId"], "--message", prompt, "--json", "--timeout", "20"]
        result = subprocess.run(cmd, env=env, cwd=home, capture_output=True, text=True, timeout=50)
        assert result.returncode == 0, result.stderr[-900:]
        response = json.loads(result.stdout)
        assert response["meta"]["agentMeta"]["agentHarnessId"] == "openclaw"
        assert response["payloads"][0]["text"] == server.reply
        events = trace.read_text().splitlines()
        want_read = case not in ("unattested", "handoff")
        assert events == ["build", "request"] + (["read"] if want_read else []), (case, events)
        assert len(server.calls) == 1
        body = server.calls.pop()
        text = json.dumps(body, ensure_ascii=False)
        assert body["messages"][-1]["content"].endswith(prompt)
        for marker in (FIRST, NEXT, "Never-released", "Other-subject", "Not-reviewed", token):
            assert text.count(marker) == int(marker == expected), (case, marker == expected)
        assert text.count("Observatory ·") == int(bool(expected))
        if expected:
            assert expected in body["messages"][-1]["content"]
        print("Embedded:", case, events, "one preference" if expected else "none", flush=True)

    rid = stage.add(FIRST)
    send("unattested")
    send("approved", FIRST)
    send("handoff")
    stage.correct(rid, NEXT)
    send("corrected", NEXT)
    stage.withdraw(rid)
    send("withdrawn")
    stage.add("Never-released")
    stage.grant.revoke()
    send("revoked")


def main():
    home = Path.home()
    assert home.parent == Path(os.environ["PROBE_ROOT"]) and not any(home.iterdir())
    stage = Stage(home / "cards")
    app = handoff.reader(stage.grant)
    uds = uvicorn.Server(uvicorn.Config(app, uds=str(home / "reader.sock"), access_log=False,
                                        log_level="error", lifespan="off"))
    with ThreadingHTTPServer(("127.0.0.1", 0), Recorder) as server:
        readers = threading.Thread(target=uds.run, daemon=True)
        recorder = threading.Thread(target=server.serve_forever, daemon=True)
        readers.start()
        recorder.start()
        try:
            end = time.monotonic() + 5
            while not uds.started:
                assert time.monotonic() < end and readers.is_alive()
                time.sleep(.01)
            run(home, server, stage)
        finally:
            uds.should_exit = True
            server.shutdown()
            readers.join(3)
            recorder.join(3)


if __name__ == "__main__":
    main()
