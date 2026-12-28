"""Read-time consolidation only. No model calls, persisted summaries or new evidence."""
from datetime import date
from typing import Annotated

from pydantic import Field, model_validator

from .policy import Strict

Day = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]


class Period(Strict):
    valid_from: Day | None = None
    valid_until: Day | None = None
    disputed: bool = False

    @model_validator(mode="after")
    def check_dates(self):
        for day in (self.valid_from, self.valid_until):
            if day:
                date.fromisoformat(day)
        if self.valid_from and self.valid_until and self.valid_from > self.valid_until:
            raise ValueError("End precedes start")
        return self


def status(row, today):
    if row["valid_until"] and row["valid_until"] < today:
        return "past"
    if row["valid_from"] and row["valid_from"] > today:
        return "upcoming"
    return "disputed" if row["disputed"] else "current"


def preview(groups):
    """Keep conditions intact: omit long claims rather than cutting off exceptions."""
    if not groups:
        return "No current facts."
    pieces = []
    for group in groups:
        value = group["value"]
        if group["tentative"]:
            value = "Tentative: " + value
        if len(pieces) < 3 and len(" · ".join([*pieces, value])) <= 132:
            pieces.append(value)
    if not pieces:
        return f"{len(groups)} current fact(s) · see full wording below."
    more = len(groups) - len(pieces)
    return " · ".join(pieces) + (f" · +{more} more" if more else "")


def consolidate(field, rows, today, runs):
    """Group exact matches without merging dates, provenance or revision IDs."""
    buckets = {key: {} for key in ("current", "disputed", "upcoming", "past")}
    for row in sorted(rows, key=lambda r: (r["valid_from"] or "", r["recorded"], r["id"]), reverse=True):
        bucket = buckets[status(row, today)]
        group = bucket.setdefault(row["value"], dict(value=row["value"], facts=[], tentative=False))
        group["facts"].append(row)
        if row["reading"] and runs[row["reading"]]["basis"] in ("uncertain", "inferred"):
            group["tentative"] = True
    # Never pick between competing preferred names by recency.
    conflict = field == "preferred_name" and len(buckets["current"]) > 1
    if conflict:
        for value, group in buckets["current"].items():
            existing = buckets["disputed"].setdefault(value, dict(value=value, facts=[], tentative=False))
            existing["facts"].extend(group["facts"])
            existing["tentative"] |= group["tentative"]
        buckets["current"].clear()
    result = {key: list(groups.values()) for key, groups in buckets.items()}
    result["summary"] = preview(result["current"])
    result["conflict"] = conflict
    return result
