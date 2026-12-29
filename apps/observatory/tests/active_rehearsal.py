"""Two independent fictional observers, a private socket and a real SDK runner."""
import os
import subprocess
import threading
import time
from pathlib import Path

import uvicorn

from observatory import active, identities, library, spaces, storage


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
            keys = {(c["subject"], c["kind"]): c["id"] for c in library.snapshot(db)["cards"]}
        for name in (agent, peer, "kit"):
            account = identities.Account(harness="invented", instance="paper-stage",
                                         kind="human" if name == "kit" else "agent", external_id=name)
            identities.link(root, sid, identities.Link(subject=local(name), account=account))
        for subject in (peer, "kit", "fern"):
            for kind, field in (("person", "preferences"), ("relationship", "interaction"),
                                ("relationship", "boundaries"), ("person", "aliases")):
                if field == "aliases" and subject != "kit":
                    continue
                key = keys[local(subject), kind]
                text = f"{agent}-{subject}-{field}"
                if field == "aliases":
                    text = "Wren, Star Bird" if agent == "rook" else "Kite"
                item = spaces.Memory(synthetic=True, experienced=spaces.now()[:10], field=field, text=text)
                rid = spaces.remember(store, key, item)["id"]
                with store.connection() as db:
                    library.edit(db, key, library.Edit(field=field, value=text, proposal=rid, previous=0))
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
