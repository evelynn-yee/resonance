"""Test-only producer. No HTTP route, reader bearer, existing store or input transcript."""
import json
import tempfile
from pathlib import Path

from observatory import library, spaces, storage


def snapshots():
    with tempfile.TemporaryDirectory() as folder:
        root = storage.Store(Path(folder) / "config", Path(folder) / "data")
        root.start()
        store = spaces.lookup(root, spaces.create(root, "rook")["id"])
        with store.connection() as db:
            for subject in ("kit", "fern"):
                spaces.identify(db, spaces.Identity(subject=subject, label=subject.title(),
                                                    aliases=[], previous=0))
            ids = {(c["kind"], c["subject"]): c["id"] for c in library.snapshot(db)["cards"]}

        def propose(kind, subject, field, text, *, approve=True):
            key = ids[kind, subject]
            item = spaces.Memory(synthetic=True, experienced=spaces.now()[:10], field=field, text=text)
            rid = spaces.remember(store, key, item)["id"]
            if approve:
                with store.connection() as db:
                    library.edit(db, key, library.Edit(field=field, value=text, proposal=rid, previous=0))
            return rid

        def project():
            # A fixed offline selection for this invented pair, not permission to
            # export a card. Exclude disputed, ambiguous and tentative values.
            selection = {
                ("soul", "rook"): ("soul", "curiosities"),
                ("person", "kit"): ("person", "preferences"),
                ("relationship", "kit"): ("relationship", "boundaries"),
            }
            result = {}
            with store.connection() as db:
                db.execute("BEGIN")
                for card in library.snapshot(db)["cards"]:
                    pair = card["kind"], card["subject"]
                    if pair not in selection or card["observer"] != "rook":
                        continue
                    label, field = selection[pair]
                    view = card["timeline"].get(field)
                    if view and not view["disputed"] and len(view["current"]) == 1:
                        group = view["current"][0]
                        if not group["tentative"]:
                            result[label] = group["value"]
            return result

        propose("person", "fern", "preferences", "Different subject")
        propose("person", "kit", "preferences", "Pending", approve=False)
        yield project()
        propose("soul", "rook", "curiosities", "Paper gears")
        propose("relationship", "kit", "boundaries", "Keep sketches private")
        rid = propose("person", "kit", "preferences", "One question")
        yield project()
        with store.connection() as db:
            row = db.execute("SELECT * FROM changes WHERE reading=?", (rid,)).fetchone()
            library.edit(db, row["card"], library.Edit(field="preferences", fact=row["fact"],
                                                       value="Two options", previous=row["id"]))
        yield project()
        with store.connection() as db:
            db.execute("DELETE FROM card_sources WHERE grant_id=(SELECT grant_id FROM readings WHERE id=?)",
                       (rid,))
        yield project()


if __name__ == "__main__":
    print(json.dumps(list(snapshots())))
