"""Local synthetic candidate submission through stdin. No privileged HTTP controls."""
import argparse
import json
import os
from pathlib import Path
import sys

from .policy import Sample, Candidate
from .processor import Processor, Reject, Verified
from .storage import Store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--override", choices=[v.value for v in Verified])
    args = parser.parse_args()
    store = Store(Path(os.getenv("OBSERVATORY_CONFIG", "/config")),
                  Path(os.getenv("OBSERVATORY_DATA", "/data")))
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError()
        sample = data.pop("sample")
        if "case" in data:
            raise ValueError()
        item = Candidate.model_validate(data | {"case": None})
        sample = Sample.model_validate(sample)
        store.status()
        job = Processor(store).submit(item, sample=sample,
                                     verified=Verified(args.override) if args.override else None)
    except Reject as exc:
        sys.exit(exc.reason)
    except (KeyError, ValueError, TypeError):
        sys.exit("Invalid synthetic submission. See README.md.")
    print(json.dumps({"id": job}))


if __name__ == "__main__":
    main()
