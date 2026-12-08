"""Tests for the canonical 18-key schema and the JSON wire normaliser."""

from __future__ import annotations

import json
import math

import pytest

from rcol import _schema

BASE = {"field_name": "f1", "form_name": "frm", "field_type": "radio"}


def test_normalise_fills_all_eighteen_keys_in_canonical_order() -> None:
    """Every record carries all 18 keys in REDCap's positional order."""
    rec = _schema.normalise(BASE)
    assert list(rec) == list(_schema.CANONICAL_COLUMNS)
    assert rec["section_header"] == ""


def test_choices_is_renamed_to_the_redcap_key() -> None:
    """rcol's `choices` becomes `select_choices_or_calculations`."""
    rec = _schema.normalise({**BASE, "choices": "1, ja | 2, nein"})
    assert rec["select_choices_or_calculations"] == "1, ja | 2, nein"
    assert "choices" not in rec


def test_german_text_survives_a_json_round_trip() -> None:
    """Umlauts are preserved through json dumps/loads."""
    rec = _schema.normalise({**BASE, "field_label": "Müdigkeit oder Erschöpfung"})
    assert json.loads(json.dumps([rec]))[0]["field_label"] == "Müdigkeit oder Erschöpfung"


def test_embedded_newlines_survive_a_json_round_trip() -> None:
    """Multi-line calculations are preserved through json."""
    calc = "round(\n  datediff([a],[b],'y')\n)"
    rec = _schema.normalise({**BASE, "field_type": "calc", "choices": calc})
    assert json.loads(json.dumps([rec]))[0]["select_choices_or_calculations"] == calc


def test_unknown_key_raises_naming_it() -> None:
    """A key outside the 18 is a SchemaError that names it."""
    with pytest.raises(_schema.SchemaError, match="field_comment"):
        _schema.normalise({**BASE, "field_comment": "x"})


def test_none_and_nan_become_empty_strings() -> None:
    """None and NaN never reach the wire."""
    rec = _schema.normalise({**BASE, "field_note": None, "text_validation_min": math.nan})
    assert rec["field_note"] == "" and rec["text_validation_min"] == ""


def test_numeric_bounds_are_not_floatified() -> None:
    """Integer bounds stringify as '0' and '120', never '0.0'."""
    rec = _schema.normalise({**BASE, "text_validation_min": 0, "text_validation_max": 120})
    assert rec["text_validation_min"] == "0" and rec["text_validation_max"] == "120"


def test_frame_to_records_forces_form_name_and_renames_choices() -> None:
    """DataFrames pass through normalise and get the forced form_name."""
    import pandas as pd

    from rcol.instruments import fal_data

    recs = _schema.frame_to_records(pd.DataFrame(fal_data), form_name="fal_t2")
    assert all(list(r) == list(_schema.CANONICAL_COLUMNS) for r in recs)
    assert all(isinstance(v, str) for r in recs for v in r.values())
    assert {r["form_name"] for r in recs} == {"fal_t2"}
    assert any(r["select_choices_or_calculations"] for r in recs)
    assert all("choices" not in r for r in recs)


def test_the_whole_package_normalises_without_raising() -> None:
    """Every shipped instrument must pass the wire normaliser.

    Written against the raw `_data` lists, not the module-level names, so that
    Task 5 converting those names to `Instrument` objects does not break it.
    """
    from rcol import instruments, rtg

    datas = [
        v
        for m in (instruments, rtg)
        for k, v in vars(m).items()
        if k.endswith("_data") and isinstance(v, list)
    ]
    assert len(datas) == 35
    for data in datas:
        _schema.normalise_all(data)


def test_float_bounds_are_stringified_without_a_decimal_point() -> None:
    """0.0 -> '0', 120.0 -> '120'; a genuine fraction survives."""
    rec = _schema.normalise({**BASE, "text_validation_min": 0.0, "text_validation_max": 120.0})
    assert rec["text_validation_min"] == "0" and rec["text_validation_max"] == "120"
    assert _schema.normalise({**BASE, "text_validation_min": 0.5})["text_validation_min"] == "0.5"


def test_float_promoted_frame_column_with_nan_has_no_decimal_bounds() -> None:
    """A pandas column of [0, NaN] is float64; it must still yield '0' and ''."""
    import pandas as pd

    df = pd.DataFrame([{**BASE, "text_validation_min": 0}, {**BASE, "text_validation_min": None}])
    assert df["text_validation_min"].dtype == "float64"
    recs = _schema.frame_to_records(df)
    assert [r["text_validation_min"] for r in recs] == ["0", ""]


@pytest.mark.parametrize("first", ["choices", "select_choices_or_calculations"])
def test_both_choices_keys_raise_in_either_order(first: str) -> None:
    """Supplying both spellings is an error, whichever comes first."""
    second = (
        "select_choices_or_calculations" if first == "choices" else "choices"
    )
    with pytest.raises(_schema.SchemaError, match="choices"):
        _schema.normalise({**BASE, first: "1, a", second: "1, b"})


def test_pd_na_becomes_an_empty_string() -> None:
    """A nullable Int64 column yields pd.NA, which must not crash the door."""
    import pandas as pd

    df = pd.DataFrame({**{k: [v] for k, v in BASE.items()}, "text_validation_min": pd.array([pd.NA], dtype="Int64")})
    assert _schema.frame_to_records(df)[0]["text_validation_min"] == ""


def test_scrambled_key_order_is_restored_with_values_in_the_right_keys() -> None:
    """Input key order is irrelevant; output order is REDCap's."""
    scrambled = {c: f"v_{c}" for c in reversed(_schema.CANONICAL_COLUMNS)}
    rec = _schema.normalise(scrambled)
    assert list(rec) == list(_schema.CANONICAL_COLUMNS)
    assert all(rec[c] == f"v_{c}" for c in _schema.CANONICAL_COLUMNS)


def test_surrounding_whitespace_is_stripped() -> None:
    """REDCap strips it on import, so rcol must send it stripped.

    Measured 2026-12-08: a multi-line calc sent with leading and trailing
    whitespace came back trimmed. Without this, verify_import raises
    VerificationError after the dictionary has already been written.
    """
    rec = _schema.normalise(
        {"field_name": "f1", "form_name": "frm", "field_type": "calc",
         "field_label": "  padded  ", "choices": "\n  if([a] > 1, 1, 0)\n   "}
    )
    assert rec["field_label"] == "padded"
    assert rec["select_choices_or_calculations"] == "if([a] > 1, 1, 0)"


def test_no_shipped_instrument_carries_stray_whitespace() -> None:
    """Every shipped cell must survive REDCap's round trip unchanged."""
    from rcol import instruments, rtg
    from rcol.instrument import Instrument

    offenders = [
        (name, rec["field_name"], col)
        for mod in (instruments, rtg)
        for name, inst in vars(mod).items()
        if isinstance(inst, Instrument)
        for rec in inst.records()
        for col, value in rec.items()
        if value != value.strip()
    ]
    assert offenders == []
