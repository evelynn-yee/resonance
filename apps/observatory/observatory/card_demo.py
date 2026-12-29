"""Run with python -m observatory.card_demo. No operational mounts or network."""
import json
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .cards import Perspective, assign, card
from .policy import Candidate, Sample
from .processor import Processor, Verified
from .storage import Store


def retain(processor, event, text, *, parent=None, candidate="line"):
    item = Candidate(scope="synthetic", authorized=True, veto=False, case=None,
                     origin="user", event_id=event, candidate_id=candidate, parent=parent)
    return processor.submit(item, sample=Sample(evidence=text, mock_response=""),
                            verified=Verified.CORRECT if parent else Verified.REMEMBER)


def main():
    with TemporaryDirectory() as folder:
        root = Path(folder)
        store = Store(root / "config", root / "data")
        store.start()
        processor = Processor(store)
        pair = Perspective(observer="rook", subject="artist-1")

        def show(stage):
            print(json.dumps({"stage": stage, **pair.model_dump(),
                              "entries": [asdict(row) for row in card(store, pair)]}, indent=2))

        for event, text in (("intro", "Call me Kit."), ("first", "Could you review my sketch?"),
                            ("second", "Could you review my draft?")):
            assign(store, pair, retain(processor, event, text))
        show("Two requests suggest a pattern, not a role")
        old = retain(processor, "role", "You are my mentor.")
        assign(store, pair, old)
        show("The subject names a role")
        new = retain(processor, "revision", "You are not my mentor.", parent=old)
        assign(store, pair, new)
        show("The role changes; the two requests still happened")


if __name__ == "__main__":
    main()
