"""Compare the dictionary rcol sent with the one REDCap stored.

Lives apart from ``upload`` so that ``_project`` (restore) and ``upload`` (add)
can share it without an import cycle.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from rcol._schema import normalise_all

_MISSING = "<missing>"
_ADDED = "<added>"


@dataclass(frozen=True)
class Discrepancy:
    """One cell where REDCap's stored dictionary differs from what was sent."""

    field_name: str
    column: str
    sent: str
    returned: str


def verify_import(
    sent: Sequence[Mapping[str, str]],
    returned: Sequence[Mapping[str, str]],
) -> list[Discrepancy]:
    """Every way REDCap's stored dictionary differs from what was sent.

    Whole-record diff, keyed by ``field_name``: a lost ``choices`` option list or
    a value moved between columns changes no field name but does change a cell.
    """
    sent_n = normalise_all(sent)
    returned_n = normalise_all(returned)
    returned_by_name = {r["field_name"]: r for r in returned_n}
    sent_names = {r["field_name"] for r in sent_n}

    found: list[Discrepancy] = []
    for rec in sent_n:
        name = rec["field_name"]
        other = returned_by_name.get(name)
        if other is None:
            found.append(Discrepancy(name, _MISSING, name, ""))
            continue
        for column, value in rec.items():
            if value != other[column]:
                found.append(Discrepancy(name, column, value, other[column]))
    for rec in returned_n:
        if rec["field_name"] not in sent_names:
            found.append(Discrepancy(rec["field_name"], _ADDED, "", rec["field_name"]))
    return found


def describe_discrepancies(items: Sequence[Discrepancy], limit: int = 20) -> str:
    lines = [
        f"  {d.field_name}: {d.column}: sent {d.sent!r}, stored {d.returned!r}"
        for d in items[:limit]
    ]
    if len(items) > limit:
        lines.append(f"  ... and {len(items) - limit} more")
    return "\n".join(lines)
