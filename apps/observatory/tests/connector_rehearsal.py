"""Test-only producer. No HTTP route, reader bearer, existing store or input transcript."""
import json
import tempfile
from pathlib import Path

from observatory import spaces, storage
from synthetic_memory import Notebook, reviewed


def snapshots():
    with tempfile.TemporaryDirectory() as folder:
        root = storage.Store(Path(folder) / "config", Path(folder) / "data")
        root.start()
        store = spaces.lookup(root, spaces.create(root, "rook")["id"])
        with store.connection() as db:
            for subject in ("kit", "fern"):
                spaces.identify(db, spaces.Identity(subject=subject, label=subject.title(), previous=0))
        notebook = Notebook(store)

        def project():
            # A fixed offline selection for this invented pair only.
            with store.connection() as db:
                db.execute("BEGIN")
                if spaces.agent_id(db) != "rook":
                    raise AssertionError("Wrong observer")
                selection = {"soul": reviewed(db, "rook", "self").get("curiosities"),
                             "person": reviewed(db, "kit", "person").get("preferences"),
                             "relationship": reviewed(db, "kit", "relationship").get("boundaries")}
                return {key: text for key, text in selection.items() if text}

        notebook.add("Different subject", "fern")
        notebook.add("Pending", hold=True)
        yield project()
        notebook.submit("Paper gears", "rook", perspective="self", field="curiosities")
        notebook.submit("Keep sketches private", perspective="relationship", field="boundaries")
        event = notebook.add("One question")
        yield project()
        replacement = notebook.add("Two options", replaces=event)
        yield project()
        notebook.withdraw(replacement)
        yield project()


if __name__ == "__main__":
    print(json.dumps(list(snapshots())))
