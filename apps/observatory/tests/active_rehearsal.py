"""Two independent fictional observers, a private socket and a real SDK runner."""
import os
import subprocess
import threading
import time
from pathlib import Path

import uvicorn

from observatory import active, library, spaces, storage


def stage(folder):
    root = storage.Store(folder / "config", folder / "data")
    root.start()
    stores = {}
    for agent, peer in (("rook", "owl"), ("owl", "rook")):
        store = stores[agent] = spaces.lookup(root, spaces.create(root, agent)["id"])
        with store.connection() as db:
            for subject in (peer, "kit", "fern"):
                aliases = ["Finch", "Blue"] if subject == "kit" else ["Blue"] if subject == "fern" else []
                spaces.identify(db, spaces.Identity(subject=subject, label=subject.title(), aliases=aliases, previous=0))
            keys = {(c["subject"], c["kind"]): c["id"] for c in library.snapshot(db)["cards"]}
        for subject in (peer, "kit", "fern"):
            for kind, field in (("person", "preferences"), ("relationship", "interaction"),
                                ("relationship", "boundaries"), ("person", "aliases")):
                if field == "aliases" and subject != "kit":
                    continue
                key = keys[subject, kind]
                text = f"{agent}-{subject}-{field}"
                if field == "aliases":
                    text = "Wren, Star Bird" if agent == "rook" else "Kite"
                item = spaces.Memory(synthetic=True, experienced=spaces.now()[:10], field=field, text=text)
                rid = spaces.remember(store, key, item)["id"]
                with store.connection() as db:
                    library.edit(db, key, library.Edit(field=field, value=text, proposal=rid, previous=0))
    return active.ActiveGrant(stores)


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
