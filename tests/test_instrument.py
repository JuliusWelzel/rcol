from __future__ import annotations

import dataclasses

import pandas as pd
import pytest

from rcol._schema import CANONICAL_COLUMNS, SchemaError
from rcol.instrument import Instrument

FIELDS = [{"field_name": "x_a", "form_name": "wrong", "field_type": "text",
           "field_label": "A", "choices": ""}]


def test_form_name_is_authoritative() -> None:
    """form_name is written onto every record, whatever the input carries."""
    inst = Instrument("x", "x_form", FIELDS)
    assert {r["form_name"] for r in inst.records()} == {"x_form"}
    assert set(inst.df["form_name"]) == {"x_form"}


def test_records_are_canonical_width_and_all_strings() -> None:
    """Every record has 18 keys and only str values."""
    inst = Instrument("x", "x_form", FIELDS)
    assert all(len(r) == 18 and all(isinstance(v, str) for v in r.values())
               for r in inst.records())


def test_rename_form_returns_new_and_does_not_mutate() -> None:
    """rename_form yields a new instrument and leaves the original alone."""
    inst = Instrument("x", "x_form", FIELDS)
    other = inst.rename_form("x_t2")
    assert other.form_name == "x_t2" and inst.form_name == "x_form"
    assert other is not inst
    assert {r["form_name"] for r in other.records()} == {"x_t2"}


def test_instrument_is_frozen() -> None:
    """Attribute assignment raises FrozenInstanceError."""
    with pytest.raises(dataclasses.FrozenInstanceError):
        Instrument("x", "x_form", FIELDS).form_name = "nope"  # type: ignore[misc]


def test_constructor_accepts_the_packages_own_umlaut_names() -> None:
    """The constructor does not validate field names; check() owns that."""
    Instrument("b", "b", [{"field_name": "bdi_ii_16_schlafstörungen"}])


def test_has_record_id() -> None:
    """has_record_id reports whether a record_id field exists."""
    assert Instrument("f", "f", [{"field_name": "record_id"}]).has_record_id()
    assert not Instrument("x", "x", FIELDS).has_record_id()


def test_df_is_a_dataframe_with_the_18_columns() -> None:
    """df is a DataFrame in canonical column order."""
    df = Instrument("x", "x_form", FIELDS).df
    assert isinstance(df, pd.DataFrame)
    assert list(df.columns) == list(CANONICAL_COLUMNS)


def test_records_return_fresh_copies() -> None:
    """Mutating the result of records() cannot corrupt the instrument."""
    inst = Instrument("x", "x_form", FIELDS)
    inst.records()[0]["field_name"] = "hacked"
    assert inst.field_names() == ["x_a"]


def test_fields_stored_as_tuple_and_requires_tuple() -> None:
    """Containers are immutable tuples."""
    inst = Instrument("x", "x_form", FIELDS, requires=["a"])
    assert isinstance(inst.fields, tuple) and inst.requires == ("a",)


def test_unknown_key_raises_schema_error() -> None:
    """Structure is validated at construction."""
    with pytest.raises(SchemaError):
        Instrument("x", "x", [{"field_name": "a", "bogus": "1"}])


def test_len_and_repr() -> None:
    """len counts fields; repr names the instrument."""
    inst = Instrument("x", "x_form", FIELDS)
    assert len(inst) == 1
    assert "x_form" in repr(inst) and "fields=1" in repr(inst)


def test_repr_html_renders_the_table() -> None:
    """Notebooks keep rendering instruments as tables."""
    assert "<table" in Instrument("x", "x_form", FIELDS)._repr_html_()


def test_instrument_is_deliberately_unhashable() -> None:
    """Instruments hold dicts, so they have value equality but no hash, like list."""
    inst = Instrument("x", "x_form", FIELDS)
    with pytest.raises(TypeError):
        {inst}
    assert inst == Instrument("x", "x_form", FIELDS)


def test_records_are_in_canonical_key_order() -> None:
    """The positional wire contract holds at the Instrument level."""
    assert list(Instrument("x", "x_form", FIELDS).records()[0]) == list(CANONICAL_COLUMNS)


def test_df_and_records_agree() -> None:
    """The two views are the same data."""
    inst = Instrument("x", "x_form", FIELDS)
    assert inst.df.to_dict("records") == inst.records()


def test_mutating_df_does_not_corrupt_the_instrument() -> None:
    """Each df access is a fresh frame, so in-place edits cannot cause drift."""
    inst = Instrument("x", "x_form", FIELDS)
    frame = inst.df
    frame["form_name"] = "hacked"
    assert inst.df.to_dict("records") == inst.records()
    assert set(inst.df["form_name"]) == {"x_form"}


def test_empty_instrument() -> None:
    """No fields gives no records and an empty 18-column frame."""
    inst = Instrument("x", "x_form", [])
    assert inst.records() == [] and len(inst) == 0
    assert list(inst.df.columns) == list(CANONICAL_COLUMNS) and len(inst.df) == 0
