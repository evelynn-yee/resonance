"""Shared disposable OpenClaw state and loopback model recorder."""
import json
import shutil
from http.server import BaseHTTPRequestHandler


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
                "allowPromptModification": True, "allowModelRequest": True}, "config": {"mode": "unified", "instance": "studio"}}}},
    }
    (home / "state/openclaw.json").write_text(json.dumps(config))
