"""Two independent fictional observers, a private socket and a real SDK runner."""
import os
import subprocess
import threading
import time
from pathlib import Path

import uvicorn

from observatory import identities, spaces, storage
import synthetic_active as active
from synthetic_memory import Notebook


def stage(folder):
    root = storage.Store(folder / "config", folder / "data")
    root.start()
    # No local subject ID equals its account ID, even for responding agents.
    def local(name):
        return "local-" + name

    for agent, peer in (("rook", "owl"), ("owl", "rook")):
        sid = spaces.create(root, local(agent))["id"]
        store = spaces.lookup(root, sid)
        with store.connection() as db:
            for subject in (peer, "kit", "fern"):
                aliases = ["Finch", "Blue"] if subject == "kit" else ["Blue"] if subject == "fern" else []
                spaces.identify(db, spaces.Identity(subject=local(subject), label=subject.title(), aliases=aliases, previous=0))
        notebook = Notebook(store)
        for name in (agent, peer, "kit"):
            account = identities.Account(harness="invented", instance="paper-stage",
                                         kind="human" if name == "kit" else "agent", external_id=name)
            identities.link(root, sid, identities.Link(subject=local(name), account=account))
        for subject in (peer, "kit", "fern"):
            for kind, field in (("person", "preferences"), ("relationship", "interaction"),
                                ("relationship", "boundaries"), ("person", "aliases")):
                if field == "aliases" and subject != "kit":
                    continue
                text = f"{agent}-{subject}-{field}"
                if field == "aliases":
                    text = "Wren, Star Bird" if agent == "rook" else "Kite"
                notebook.submit(text, local(subject), perspective=kind, field=field)
        notebook.consolidate()
    return active.ActiveGrant(root)


def main():
    home = Path(os.environ["HOME"])
    grant = stage(home / "active")
    path = home / "active.sock"
    server = uvicorn.Server(uvicorn.Config(active.reader(grant), uds=str(path), access_log=False,
                                           log_level="error", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(500):
            if server.started:
                break
            time.sleep(.01)
        assert server.started
        env = dict(os.environ, OBSERVATORY_REHEARSAL_SOCKET=str(path), OBSERVATORY_REHEARSAL_TOKEN=grant.token,
                   OPENCLAW_STATE_DIR=str(home / "active-state"))
        subprocess.run(["node", "--test", "tests/active-sdk.js"], env=env, cwd=home / "plugin",
                       check=True, timeout=45)
    finally:
        grant.token = None
        server.should_exit = True
        thread.join(5)
        assert not thread.is_alive()


if __name__ == "__main__":
    main()
