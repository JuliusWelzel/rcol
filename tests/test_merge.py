from __future__ import annotations

import dataclasses

import pytest

from rcol import instruments as inst
from rcol import rtg
from rcol._merge import MergeResult, merge
from rcol._schema import CANONICAL_COLUMNS, normalise
from rcol.errors import (
    DuplicateFieldError,
    FormExistsError,
    MissingDependencyError,
    RcolError,
)
from rcol.instrument import Instrument


def _rec(name: str, form: str, **kw: str) -> dict[str, str]:
    return normalise({"field_name": name, "form_name": form, "field_type": "text",
                      "field_label": name, **kw})


EXISTING = [
    _rec("record_id", "demo"),
    _rec("dob", "demo", text_validation_type_or_show_slider_number="date_ymd"),
    _rec("note", "demo", field_note="keep me"),
]
EXISTING_WITH_MOCA = [*EXISTING, _rec("moca_total", "moca")]

SOME_INSTRUMENT = Instrument("x", "x_form", [{"field_name": "x_a", "field_type": "text"},
                                            {"field_name": "x_b", "field_type": "text"}])


def test_existing_records_are_kept_verbatim_and_in_order() -> None:
    result = merge(EXISTING, [SOME_INSTRUMENT], record_id="record_id")
    assert result.records[:len(EXISTING)] == list(EXISTING)
    assert [r["field_name"] for r in result.records[len(EXISTING):]] == ["x_a", "x_b"]


def test_fal_record_id_record_is_dropped_and_reported() -> None:
    result = merge(EXISTING, [inst.fal], record_id="record_id")
    assert "record_id" in result.dropped_fields
    kept = [r for r in result.records if r["field_name"] == "record_id"]
    assert kept == [EXISTING[0]]


def test_fal_record_id_with_error_mode_is_refused() -> None:
    with pytest.raises(DuplicateFieldError, match="record_id"):
        merge(EXISTING, [inst.fal], record_id="record_id", on_record_id="error")


def test_empty_project_keeps_record_id_as_field_one() -> None:
    """Q8 measured that REDCap takes the FIRST field as the record ID."""
    result = merge([], [inst.fal], record_id=None)
    assert result.records[0]["field_name"] == "record_id"
    assert result.record_id_field == "record_id"
    assert result.dropped_fields == []


def test_every_merged_record_carries_18_keys_in_canonical_order() -> None:
    """Key order is the wire contract — measured, see the spec."""
    result = merge(EXISTING, [SOME_INSTRUMENT], record_id="record_id")
    assert all(list(r) == list(CANONICAL_COLUMNS) for r in result.records)


def test_existing_records_missing_keys_are_widened_to_canonical() -> None:
    sparse = [{"field_name": "record_id", "form_name": "demo"}]
    result = merge(sparse, [SOME_INSTRUMENT], record_id="record_id")
    assert all(list(r) == list(CANONICAL_COLUMNS) for r in result.records)


def test_existing_form_name_is_refused() -> None:
    with pytest.raises(FormExistsError, match="moca"):
        merge(EXISTING_WITH_MOCA, [rtg.moca], record_id="record_id")


def test_all_colliding_forms_are_reported_at_once() -> None:
    existing = [*EXISTING, _rec("a1", "alpha"), _rec("b1", "beta")]
    ins = [Instrument("a", "alpha", [{"field_name": "n1"}]),
           Instrument("b", "beta", [{"field_name": "n2"}])]
    with pytest.raises(FormExistsError) as e:
        merge(existing, ins, record_id="record_id")
    assert "alpha" in str(e.value) and "beta" in str(e.value)


def test_same_form_name_twice_in_upload_is_refused() -> None:
    a = Instrument("a", "same", [{"field_name": "n1"}])
    b = Instrument("b", "same", [{"field_name": "n2"}])
    with pytest.raises(FormExistsError, match="same"):
        merge(EXISTING, [a, b], record_id="record_id")


def test_form_collision_is_checked_before_duplicates() -> None:
    dup = Instrument("d", "demo", [{"field_name": "dob"}])
    with pytest.raises(FormExistsError):
        merge(EXISTING, [dup], record_id="record_id")


def test_both_moca_variants_are_refused_listing_all_five() -> None:
    with pytest.raises(DuplicateFieldError) as e:
        merge([], [inst.moca, rtg.moca.rename_form("moca_b")], record_id=None)
    for name in ("moca_abstraction", "moca_digits", "moca_fluency",
                 "moca_letter_a", "moca_repetition"):
        assert name in str(e.value)


def test_duplicates_with_existing_fields_are_refused() -> None:
    clash = Instrument("c", "c_form", [{"field_name": "dob"}, {"field_name": "note"}])
    with pytest.raises(DuplicateFieldError) as e:
        merge(EXISTING, [clash], record_id="record_id")
    assert "dob" in str(e.value) and "note" in str(e.value)


def test_missing_dob_dependency_is_refused_naming_the_provider() -> None:
    with pytest.raises(MissingDependencyError) as e:
        merge([], [rtg.moca], record_id=None)
    assert "dob" in str(e.value)
    assert "study_participant_information" in str(e.value)


def test_all_missing_tokens_and_instruments_are_reported() -> None:
    with pytest.raises(MissingDependencyError) as e:
        merge([], [rtg.fal_initial_questionnaire, rtg.moca], record_id=None)
    msg = str(e.value)
    assert "sex" in msg and "dob" in msg
    assert "fal_initial_questionnaire" in msg and "moca" in msg


def test_dependency_satisfied_when_provider_is_uploaded_together() -> None:
    merge([], [rtg.study_participant_information, rtg.moca], record_id=None)


def test_dependency_satisfied_by_existing_project_field() -> None:
    merge(EXISTING, [rtg.moca], record_id="record_id")


def test_result_summary_fields() -> None:
    result = merge(EXISTING, [SOME_INSTRUMENT], record_id="record_id")
    assert result.forms_kept == ["demo"]
    assert result.forms_added == ["x_form"]
    assert result.record_id_field == "record_id"
    assert result.fields_before == 3 and result.fields_after == 5
    assert result.dropped_fields == []


def test_inputs_are_not_mutated_and_result_is_frozen() -> None:
    before = [dict(r) for r in EXISTING]
    result = merge(EXISTING, [SOME_INSTRUMENT], record_id="record_id")
    result.records[0]["field_label"] = "changed"
    assert EXISTING == before
    assert SOME_INSTRUMENT.records()[0]["field_label"] == ""
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.fields_after = 0  # type: ignore[misc]
    assert isinstance(result, MergeResult)


def test_record_id_must_agree_with_existing_first_field() -> None:
    for bad in ("dob", None):
        with pytest.raises(RcolError) as e:
            merge(EXISTING, [SOME_INSTRUMENT], record_id=bad)
        assert not isinstance(e.value, ValueError)
    with pytest.raises(RcolError) as e:
        merge([], [SOME_INSTRUMENT], record_id="record_id")
    assert not isinstance(e.value, ValueError)


def test_unknown_on_record_id_is_refused_as_rcol_error_not_value_error() -> None:
    with pytest.raises(RcolError) as e:
        merge(EXISTING, [SOME_INSTRUMENT], record_id="record_id", on_record_id="keep")
    assert not isinstance(e.value, ValueError)


def test_dependency_hint_is_computed_from_the_package() -> None:
    needs = Instrument("n", "n_form", [{"field_name": "n_a"}], requires=["sex", "foo_zzz"])
    with pytest.raises(MissingDependencyError) as e:
        merge([], [needs], record_id=None)
    msg = str(e.value)
    assert "[sex] is provided by rtg.study_participant_information" in msg
    assert "no instrument in rcol provides [foo_zzz]" in msg


def test_canonical_existing_records_pass_through_unchanged() -> None:
    result = merge(EXISTING, [SOME_INSTRUMENT], record_id="record_id")
    assert result.records[:3] == EXISTING
    assert all(list(a) == list(b) for a, b in zip(result.records, EXISTING))


def test_form_name_that_mangles_onto_an_existing_form_is_refused() -> None:
    """REDCap would rewrite 'Demo' to 'demo' and merge the new fields into that form."""
    sneaky = Instrument("s", "Demo", [{"field_name": "s_a", "field_type": "text"}])
    with pytest.raises(FormExistsError, match="Demo"):
        merge(EXISTING, [sneaky], record_id="record_id")


def test_two_new_forms_that_mangle_together_are_refused() -> None:
    a = Instrument("a", "My Form", [{"field_name": "a_a", "field_type": "text"}])
    b = Instrument("b", "my_form", [{"field_name": "b_a", "field_type": "text"}])
    with pytest.raises(FormExistsError):
        merge(EXISTING, [a, b], record_id="record_id")
