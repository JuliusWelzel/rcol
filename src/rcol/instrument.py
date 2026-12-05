"""The :class:`Instrument` container: one REDCap instrument as canonical records."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import pandas as pd

from rcol._schema import CANONICAL_COLUMNS, normalise


@dataclass(frozen=True)
class Instrument:
    """An immutable REDCap instrument.

    ``fields`` is normalised once at construction (``SchemaError`` on an unknown
    key) and stored as a tuple of canonical 18-key records. ``form_name`` is
    authoritative and overwrites whatever the input records carry. Field names
    are not validated here; ``check()`` owns that.
    """

    name: str
    form_name: str
    fields: Sequence[Mapping[str, object]]
    requires: Sequence[str] = ()

    # Value equality without hashability, like list: fields holds dicts, which are unhashable.
    __hash__ = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        records = tuple(
            normalise({**f, "form_name": self.form_name}) for f in self.fields
        )
        object.__setattr__(self, "fields", records)
        object.__setattr__(self, "requires", tuple(self.requires))

    @property
    def df(self) -> pd.DataFrame:
        """A fresh DataFrame built from ``records()`` on every access.

        Deliberately not cached: a shared frame could be edited in place and
        then disagree with the wire records. Do not add caching.
        """
        return pd.DataFrame(self.records(), columns=list(CANONICAL_COLUMNS))

    def records(self) -> list[dict[str, str]]:
        """Fresh canonical wire records; mutating them cannot affect the instrument."""
        return [dict(r) for r in self.fields]

    def field_names(self) -> list[str]:
        """The ``field_name`` of every record, in order."""
        return [str(r["field_name"]) for r in self.fields]

    def has_record_id(self) -> bool:
        """Whether this instrument defines a ``record_id`` field."""
        return "record_id" in self.field_names()

    def rename_form(self, new_form_name: str) -> Instrument:
        """Return a copy with ``form_name`` replaced; the original is untouched."""
        return dataclasses.replace(self, form_name=new_form_name)

    def __len__(self) -> int:
        return len(self.fields)

    def __repr__(self) -> str:
        return (
            f"Instrument(name={self.name!r}, form_name={self.form_name!r}, "
            f"fields={len(self)})"
        )

    def _repr_html_(self) -> str:
        # pandas types _repr_html_ as returning str | None; DataFrames always return str.
        return self.df._repr_html_()  # type: ignore[operator,return-value]
