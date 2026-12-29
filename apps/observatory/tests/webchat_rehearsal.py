"""Opt-in protocol test. Disposable Gateway, synthetic principals, no memory grant."""
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import threading
import time
from http.client import HTTPConnection, HTTPException
from http.server import ThreadingHTTPServer

from authority_rehearsal import memory_slot
from embedded_rehearsal import Recorder, configure


class WebRecorder(Recorder):
    def do_POST(self):
        index = len(self.server.calls)
        self.server.response_id = f"chatcmpl-paper-{index}"
        self.server.reply = f"Fold-{index}"
        super().do_POST()


def prepare(home, recorder_port):
    configure(home, recorder_port)
    (home / "observatory/index.js").write_text('export { default } from "./tests/webchat-observer.js";\n')
    cfg = home / "state/openclaw.json"
    config = json.loads(cfg.read_text())
    memory_slot(home, config["plugins"])
    config["memory"]["search"]["enabled"] = True
    config["agents"]["defaults"]["heartbeat"] = {"every": "0m"}
    # An explicit empty tool set aborts scheduled turns. The responder never calls a tool.
    config["tools"] = {"allow": ["session_status"]}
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


def exercise(home, server):
    sdk = Path(os.environ["OPENCLAW_ROOT"])
    cfg = prepare(home, server.server_port)
    (home / "tmp").mkdir(mode=0o700)
    env = dict(PATH=os.environ["PATH"], HOME=str(home), TMPDIR=str(home / "tmp"),
               OPENCLAW_CONFIG_PATH=str(cfg), OPENCLAW_STATE_DIR=str(home / "state"),
               OPENCLAW_ROOT=str(sdk), OPENCLAW_LOG_DIR=str(home / "logs"), OPENCLAW_NO_RESPAWN="1",
               OPENCLAW_DISABLE_BONJOUR="1", OPENCLAW_NO_AUTO_UPDATE="1")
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
            client = subprocess.run(["node", "observatory/tests/webchat-client.js"], cwd=home, env=env,
                                    capture_output=True, text=True, timeout=100)
            if client.returncode:
                # Keep authenticated frames, generated profiles and server logs in scratch only.
                frames = [s.split("webchat-client.js:")[-1].split(")")[0] for s in client.stderr.splitlines()
                          if "webchat-client.js:" in s and s.strip().startswith("at ")]
                raise AssertionError(f"WebChat fixture failed at client lines {frames[:3]}")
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
    titles = 0
    for body in server.calls:
        assert body["model"] == "no-inference" and "store" not in body
        assert "Observatory ·" not in json.dumps(body, ensure_ascii=False)
        if body["messages"][0]["content"].startswith("Generate a concise session title"):
            titles += 1
        else:
            assert "Paper bird?" in body["messages"][-1]["content"]
    assert len(server.calls) - titles == 5, "Unexpected turn count"
    print(f"WebChat: 5 turns, {titles} separate title requests, no card reader, clean shutdown")


if __name__ == "__main__":
    home = Path.home()
    assert __debug__ and home.parent == Path(os.environ["PROBE_ROOT"]) and not any(home.iterdir())
    with ThreadingHTTPServer(("127.0.0.1", 0), WebRecorder) as server:
        server.calls = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            exercise(home, server)
        finally:
            server.shutdown()
            thread.join(3)
