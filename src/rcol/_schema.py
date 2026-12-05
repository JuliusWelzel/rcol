"""Canonical REDCap data-dictionary schema and the JSON wire path.

REDCap reads a metadata payload positionally, even for ``format=json``, so
every record sent must carry all 18 keys, under REDCap's exact API names, in
REDCap's exact order. This module is the only place that shape is defined;
everything bound for REDCap passes through :func:`normalise`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pandas as pd

CANONICAL_COLUMNS: tuple[str, ...] = (
    "field_name",
    "form_name",
    "section_header",
    "field_type",
    "field_label",
    "select_choices_or_calculations",
    "field_note",
    "text_validation_type_or_show_slider_number",
    "text_validation_min",
    "text_validation_max",
    "identifier",
    "branching_logic",
    "required_field",
    "custom_alignment",
    "question_number",
    "matrix_group_name",
    "matrix_ranking",
    "field_annotation",
)

# rcol's historical key name -> REDCap's API name. Sending `choices` to REDCap
# imports without error but silently discards the options.
ALIASES: dict[str, str] = {"choices": "select_choices_or_calculations"}


class SchemaError(ValueError):
    """A record does not fit the canonical 18-key schema."""


def _to_str(value: object) -> str:
    """Stringify a wire value; None and NaN become ``""``; no float detour."""
    if value is None:
        return ""
    try:
        if value != value:  # NaN is the only value != itself
            return ""
    except TypeError:  # pd.NA: "boolean value of NA is ambiguous"; it is missing
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def normalise(record: Mapping[str, object]) -> dict[str, str]:
    """Return ``record`` as 18 string values in REDCap's canonical key order."""
    renamed: dict[str, object] = {}
    for key, value in record.items():
        target = ALIASES.get(key, key)
        if target in renamed:
            raise SchemaError(f"duplicate key after aliasing: {key!r} -> {target!r}")
        renamed[target] = value
    unknown = [k for k in renamed if k not in CANONICAL_COLUMNS]
    if unknown:
        raise SchemaError(f"unknown key(s) not in the 18 REDCap columns: {unknown}")
    return {col: _to_str(renamed.get(col)) for col in CANONICAL_COLUMNS}


def normalise_all(records: Iterable[Mapping[str, object]]) -> list[dict[str, str]]:
    """Normalise every record."""
    return [normalise(r) for r in records]


def frame_to_records(df: pd.DataFrame, form_name: str | None = None) -> list[dict[str, str]]:
    """Convert a DataFrame to wire records; the single door pandas passes through.

    When ``form_name`` is given it overwrites ``form_name`` on every record.
    """
    records = normalise_all(df.to_dict(orient="records"))
    if form_name is not None:
        for rec in records:
            rec["form_name"] = form_name
    return records
