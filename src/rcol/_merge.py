"""Additive merge of new instruments into an existing REDCap data dictionary.

REDCap's metadata import replaces the whole dictionary and deletes every form
absent from the payload, so adding an instrument means exporting the existing
dictionary, merging, and importing the union. This module is the merge step. It
is pure (no I/O, no REDCap calls) and is the last place a mistake can be caught
before a payload reaches a live project. Nothing was uploaded if it raises.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from rcol._check import mangle
from rcol._schema import normalise
from rcol.errors import (
    DuplicateFieldError,
    FormExistsError,
    MissingDependencyError,
    RcolError,
)
from rcol.instrument import Instrument


def _provider_hint(missing: Sequence[str]) -> str:
    """Name the rcol instruments that provide each missing token, or say none do."""
    from rcol._check import discover  # lazy: imports the instrument modules

    catalogue = discover()
    parts = []
    for token in missing:
        providers = [k for k, i in catalogue.items() if token in i.field_names()]
        if providers:
            parts.append(f"[{token}] is provided by {', '.join(providers)}")
        else:
            parts.append(f"no instrument in rcol provides [{token}]")
    return "; ".join(parts)


@dataclass(frozen=True)
class MergeResult:
    """The merged dictionary plus a summary of what the merge did.

    ``record_id_field`` is the ``field_name`` of ``records[0]``: REDCap takes the
    first field as the record ID, so on an empty project argument order decides it.
    """

    records: list[dict[str, str]]
    forms_kept: list[str]
    forms_added: list[str]
    dropped_fields: list[str]
    record_id_field: str
    fields_before: int
    fields_after: int


def _unique(items: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(items))


def merge(
    existing: Sequence[Mapping[str, str]],
    instruments: Sequence[Instrument],
    *,
    record_id: str | None,
    on_record_id: str = "drop",
) -> MergeResult:
    """Append ``instruments`` to ``existing`` without touching existing rows.

    Checks run in order (form collision, record_id resolution, duplicate field
    names, dependencies); each reports every violation it finds, not the first.
    """
    if on_record_id not in ("drop", "error"):
        raise RcolError(
            f"on_record_id must be 'drop' or 'error', got {on_record_id!r}. "
            "Nothing was uploaded."
        )

    # Existing rows are normalised only to guarantee the wire shape; a row the
    # server exported in canonical form comes back equal to itself.
    kept = [normalise(r) for r in existing]

    # record_id is positional in REDCap, so it must describe the existing first field.
    if kept and record_id != kept[0]["field_name"]:
        raise RcolError(
            f"record_id={record_id!r} does not match the project's first field "
            f"{kept[0]['field_name']!r}, which REDCap uses as the record ID. "
            "Nothing was uploaded."
        )
    if not kept and record_id is not None:
        raise RcolError(
            f"record_id={record_id!r} was given but the project has no fields; "
            "pass record_id=None for an empty project. Nothing was uploaded."
        )

    # 1. Form collisions, against the project and within the upload.
    existing_forms = _unique([r["form_name"] for r in kept])
    # Compared after mangle(): REDCap rewrites a form name on import, and a
    # rewritten name that lands on an existing form merges the fields into it.
    seen = {mangle(f) for f in existing_forms}
    collisions: list[str] = []
    for ins in instruments:
        if mangle(ins.form_name) in seen:
            collisions.append(ins.form_name)
        seen.add(mangle(ins.form_name))
    if collisions:
        raise FormExistsError(
            f"form(s) already exist in the project or appear twice in this upload: "
            f"{_unique(collisions)}. Adding is additive only; nothing was replaced "
            "and nothing was uploaded."
        )

    # 2. record_id resolution.
    incoming: list[dict[str, str]] = []
    dropped: list[str] = []
    refused: list[str] = []
    for ins in instruments:
        for rec in ins.records():
            if record_id is not None and rec["field_name"] == record_id:
                if on_record_id == "error":
                    refused.append(f"{record_id!r} in {ins.name!r}")
                else:
                    dropped.append(record_id)
                continue
            incoming.append(rec)
    if refused:
        raise DuplicateFieldError(
            f"the project already has record-ID field {record_id!r}; "
            f"incoming instrument(s) define it again: {refused}. "
            "Nothing was uploaded."
        )

    merged = kept + incoming

    # 3. Duplicate field names across the whole result, grouped by name.
    by_name: dict[str, list[str]] = {}
    for rec in merged:
        by_name.setdefault(rec["field_name"], []).append(rec["form_name"])
    dups = {n: forms for n, forms in by_name.items() if len(forms) > 1}
    if dups:
        lines = "; ".join(f"{n!r} in forms {forms}" for n, forms in dups.items())
        raise DuplicateFieldError(
            f"field names are project-global and would appear more than once: "
            f"{lines}. Nothing was uploaded."
        )

    # 4. Dependencies, against existing and incoming field names together.
    present = set(by_name)
    problems: list[str] = []
    all_missing: list[str] = []
    for ins in instruments:
        missing = [t for t in ins.requires if t not in present]
        if missing:
            problems.append(f"{ins.name!r} needs {missing}")
            all_missing.extend(missing)
    if problems:
        raise MissingDependencyError(
            f"{'; '.join(problems)}, which are in neither the project nor this upload. "
            f"{_provider_hint(_unique(all_missing))}. Nothing was uploaded."
        )

    return MergeResult(
        records=merged,
        forms_kept=existing_forms,
        forms_added=[i.form_name for i in instruments],
        dropped_fields=dropped,
        record_id_field=merged[0]["field_name"] if merged else "",
        fields_before=len(kept),
        fields_after=len(merged),
    )
