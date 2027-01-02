"""Probe real host permissions without simulated hook facts, credentials or card data."""
import json
import os
import subprocess
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from embedded_rehearsal import Recorder, configure

SESSION_KEY = "agent:rook:invented:direct:kit"
SESSION_ID = "00000000-0000-4000-8000-000000000001"
BUILD = "before_prompt_build"
REQUEST = "before_model_request"
BOTH = [BUILD, REQUEST]


def memory_slot(home, plugins):
    # Registration selects the native provider path. It cannot mint an audience,
    # supply evidence or acquire the real Gateway's memory slot.
    plugin = home / "probe-memory"
    plugin.mkdir()
    manifest = dict(id="probe-memory", kind="memory",
                    configSchema=dict(type="object", properties={}, additionalProperties=False))
    (plugin / "openclaw.plugin.json").write_text(json.dumps(manifest))
    (plugin / "package.json").write_text(json.dumps(dict(name="probe-memory", version="0.0.1",
        type="module", openclaw=dict(extensions=["./index.js"]))))
    (plugin / "index.js").write_text('''export default {
      id: "probe-memory", name: "Empty memory", kind: "memory",
      register(api) {
        api.registerMemoryCapability({ providerRuntime: {
          open: async () => ({ provider: null, error: "No memory data" }),
        } });
      },
    };''')
    plugins["allow"].append("probe-memory")
    plugins["load"]["paths"].append(str(plugin))
    plugins["slots"] = {"memory": "probe-memory"}
    plugins["entries"]["probe-memory"] = {"enabled": True}


def probe(home, server, label, audience, *, mode="exec", native=True, deny=None, hooks=BOTH):
    configure(home, server.server_port)
    (home / "observatory/index.js").write_text('export { default } from "./tests/authority.js";\n')
    cfg = home / "state/openclaw.json"
    config = json.loads(cfg.read_text())
    config["memory"]["search"]["enabled"] = True
    plugins = config["plugins"]
    if native:
        memory_slot(home, plugins)
    else:
        plugins["allow"].append("memory-core")
    policy = plugins["entries"]["observatory"]["hooks"]
    if deny == "allowModelRequest":
        del policy[deny]  # default deny
    elif deny:
        policy[deny] = False
    cfg.write_text(json.dumps(config))
    env = dict(PATH=os.environ["PATH"], HOME=str(home), OPENCLAW_STATE_DIR=str(home / "state"),
               OPENCLAW_CONFIG_PATH=str(cfg), OPENCLAW_NO_RESPAWN="1", OPENCLAW_LOG_DIR=str(home / "logs"))
    if mode == "exec":
        args = ["exec", "--config", str(cfg), "--cwd", str(home / "workspace"),
                "--model", "fixture-only/no-inference", "Paper bird?"]
    else:
        # Hold the direct-looking key constant. Only the durable chat type varies.
        if mode in ("direct", "group"):
            seed = '''import { resolveStorePath, upsertSessionEntry } from "openclaw/plugin-sdk/session-store-runtime";
              const [sessionKey, sessionId, chatType] = process.argv.slice(1);
              const agentId = "rook", storePath = resolveStorePath(undefined, { agentId });
              if (!storePath.startsWith(process.env.OPENCLAW_STATE_DIR + "/")) throw Error("Wrong store");
              await upsertSessionEntry({agentId, storePath, sessionKey, sessionId,
                entry: {sessionId, updatedAt: Date.now(), chatType}});'''
            subprocess.run(["node", "--input-type=module", "-e", seed, SESSION_KEY,
                            SESSION_ID, mode], env=env, cwd=home, timeout=20, check=True)
        args = ["--local", "--agent", "rook", "--session-key", SESSION_KEY,
                "--session-id", SESSION_ID, "--message", "Paper bird?"]
    server.reply = "Reply " + label
    server.response_id = "chatcmpl-" + label
    server.calls = []
    cmd = ["node", str(Path(os.environ["OPENCLAW_ROOT"]) / "openclaw.mjs"), "agent", *args,
           "--json", "--timeout", "20"]
    result = subprocess.run(cmd, env=env, cwd=home, capture_output=True, text=True, timeout=50)
    assert result.returncode == 0, result.stderr[-900:]
    assert json.loads(result.stdout)["payloads"][0]["text"] == server.reply
    assert len(server.calls) == 1
    body = server.calls.pop()
    facts = [json.loads(line) for line in (home / "facts").read_text().splitlines()]
    assert {"registered": True} in facts
    events = [f for f in facts if not f.get("registered")]
    assert [f.get("hook") for f in events] == hooks, (label, events)
    for event in events:
        assert event["audience"] == audience, (label, event)
        assert event["before"] == event["after"] == (audience != "none"), (label, event)
        assert event["bound"] == (audience != "none"), (label, event)
        assert not event["direct"] and not event["external"], (label, event)
        if event["hook"] == REQUEST:
            assert event["owner"], (label, event)
    marker = REQUEST in hooks and audience == "owner-private"
    assert json.dumps(body).count("permission-canary") == int(marker), label
    assert body["messages"][-1]["content"].startswith("permission-canary ") == marker
    print(f"Authority: {label}: {len(events)} hooks; {audience if events else 'blocked'}; marker={marker}", flush=True)


def main():
    root = Path(os.environ["PROBE_ROOT"])
    assert __debug__ and root == Path.home().parent and not any(Path.home().iterdir()) and (root / "plugin/tests/authority.js").is_file()
    with ThreadingHTTPServer(("127.0.0.1", 0), Recorder) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()

        def check(*args, **kwargs):
            with tempfile.TemporaryDirectory(dir=root) as folder:
                probe(Path(folder), server, *args, **kwargs)

        try:
            check("native-exec", "owner-private")
            check("core-exec", "none", native=False)
            check("unstamped", "none", mode="new")
            check("direct", "owner-private", mode="direct")
            check("group", "conversation", mode="group")
            check("request-default", "owner-private", deny="allowModelRequest", hooks=[BUILD])
            check("no-prompt", None, deny="allowPromptModification", hooks=[])
            check("no-conversation", None, deny="allowConversationAccess", hooks=[])
        finally:
            server.shutdown()
            worker.join(3)


if __name__ == "__main__":
    main()
