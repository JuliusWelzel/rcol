from __future__ import annotations

import json

import pytest
from requests.exceptions import ReadTimeout

from rcol import instruments as inst
from rcol import rtg
from rcol._schema import CANONICAL_COLUMNS, normalise, normalise_all
from rcol.errors import (
    MissingDependencyError,
    ProjectStatusError,
    RcolError,
    VerificationError,
)
from rcol.instrument import Instrument
from rcol.upload import Discrepancy, UploadResult, add_instruments, verify_import
from conftest import FakeProject


def _rec(name: str, form: str, **kw: str) -> dict[str, str]:
    return normalise({"field_name": name, "form_name": form, "field_type": "text",
                      "field_label": name, **kw})


EXISTING = [
    _rec("record_id", "demographics"),
    _rec("dob", "demographics", text_validation_type_or_show_slider_number="date_ymd"),
]


def test_plan_only_sends_nothing(tmp_path) -> None:
    p = FakeProject(records=EXISTING)
    result = add_instruments(p, inst.tmt, plan_only=True, backup_dir=tmp_path)
    assert result.uploaded is False
    assert p.last_import is None
    assert list(tmp_path.iterdir()) == []  # plan_only writes no backup either


def test_upload_preserves_existing_forms() -> None:
    p = FakeProject(records=EXISTING)
    result = add_instruments(p, inst.tmt, backup=False)
    assert "demographics" in result.forms_kept
    assert "demographics" in {r["form_name"] for r in p.last_import}
    assert result.uploaded is True


def test_wire_payload_is_dicts_of_18_keys_in_canonical_order() -> None:
    """The measured contract: REDCap reads this payload positionally."""
    p = FakeProject(records=EXISTING)
    add_instruments(p, inst.tmt, backup=False)
    assert isinstance(p.last_import, list)
    assert all(list(r) == list(CANONICAL_COLUMNS) for r in p.last_import)
    assert all(isinstance(v, str) for r in p.last_import for v in r.values())


def test_silent_mangling_is_caught_and_raises(tmp_path, monkeypatch) -> None:
    """REDCap rewrites bad names without erroring — the re-export must catch it.

    The brief used bdi_ii, whose generated names are clean today, so they cannot
    mangle. check() rejects any name that would mangle, so it is bypassed here to
    exercise the verification layer as the second line of defence.
    """
    monkeypatch.setattr("rcol.upload.check", lambda instruments: [])
    bad = Instrument("bad", "bad_form", [{"field_name": "Bdi Item_16", "field_type": "text"}])
    p = FakeProject(records=EXISTING, mangle_on_import=True)
    with pytest.raises(VerificationError, match="Bdi Item_16") as e:
        add_instruments(p, bad, backup_dir=tmp_path)
    assert "redcap_dictionary_" in str(e.value)  # names the backup


def test_dropped_choices_through_add_instruments_raise(tmp_path) -> None:
    class Dropping(FakeProject):
        def export_metadata(self, format_type="json"):
            if self.last_import is None:
                return super().export_metadata(format_type)
            return [{**r, "select_choices_or_calculations": ""} for r in self.last_import]

    p = Dropping(records=EXISTING)
    with pytest.raises(VerificationError, match="select_choices_or_calculations"):
        add_instruments(p, inst.moca, backup_dir=tmp_path)


def test_silently_dropped_choices_are_caught() -> None:
    """A lost option list changes no field_name — the diff must be over whole records."""
    sent = [{"field_name": "q", "field_type": "radio",
             "select_choices_or_calculations": "1, ja | 2, nein"}]
    returned = [{"field_name": "q", "field_type": "radio",
                 "select_choices_or_calculations": ""}]
    discrepancies = verify_import(sent, returned)
    assert len(discrepancies) == 1
    assert discrepancies[0].column == "select_choices_or_calculations"
    assert discrepancies[0].returned == ""


def test_verify_reports_missing_and_added_fields() -> None:
    sent = [{"field_name": "a"}, {"field_name": "b"}]
    returned = [{"field_name": "a"}, {"field_name": "c"}]
    found = {(d.field_name, d.column) for d in verify_import(sent, returned)}
    assert found == {("b", "<missing>"), ("c", "<added>")}


def test_verify_catches_value_moved_between_columns() -> None:
    sent = [{"field_name": "q", "field_label": "L", "field_note": "N"}]
    returned = [{"field_name": "q", "field_label": "N", "field_note": "L"}]
    cols = {d.column for d in verify_import(sent, returned)}
    assert cols == {"field_label", "field_note"}


def test_verify_identical_is_empty() -> None:
    assert verify_import(EXISTING, [dict(r) for r in EXISTING]) == []


def test_clean_import_reports_no_discrepancies() -> None:
    p = FakeProject(records=EXISTING)
    result = add_instruments(p, inst.tmt, backup=False)
    assert result.discrepancies == []


def test_wire_payload_never_carries_rcols_own_choices_key() -> None:
    """Measured: options sent under `choices` are silently discarded."""
    p = FakeProject(records=EXISTING)
    add_instruments(p, inst.moca, backup=False)
    assert all("choices" not in r for r in p.last_import)
    assert any(r["select_choices_or_calculations"] for r in p.last_import)


def test_backup_is_written_before_upload(tmp_path) -> None:
    p = FakeProject(records=EXISTING)
    result = add_instruments(p, inst.tmt, backup_dir=tmp_path)
    saved = json.loads(result.project_backup.read_text(encoding="utf-8"))
    assert saved == normalise_all(EXISTING)   # the backup is what read_dictionary returned


def test_failed_backup_aborts_the_upload(tmp_path) -> None:
    p = FakeProject(records=EXISTING)
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(RcolError):
        add_instruments(p, inst.tmt, backup_dir=blocker / "sub")
    assert p.last_import is None


def test_timeout_reports_actual_project_state_not_nothing_uploaded() -> None:
    p = FakeProject(records=EXISTING, import_raises=ReadTimeout())
    with pytest.raises(RcolError) as e:
        add_instruments(p, inst.tmt, backup=False)
    assert "nothing was uploaded" not in str(e.value).lower()
    assert "demographics" in str(e.value)


def test_timeout_with_failed_reexport_says_so_and_names_backup(tmp_path) -> None:
    p = FakeProject(records=EXISTING, import_raises=ReadTimeout())
    calls = {"n": 0}
    real = p.export_metadata

    def flaky(format_type="json"):
        calls["n"] += 1
        if calls["n"] > 2:  # read_dictionary + backup succeed, re-export fails
            raise RuntimeError("down")
        return real(format_type)

    p.export_metadata = flaky
    with pytest.raises(RcolError) as e:
        add_instruments(p, inst.tmt, backup_dir=tmp_path)
    msg = str(e.value)
    assert "nothing was uploaded" not in msg.lower()
    assert "could not" in msg.lower()
    assert "redcap_dictionary_" in msg


def test_refusal_happens_before_any_write() -> None:
    p = FakeProject(records=EXISTING[:1])  # no "dob", which rtg.moca requires
    with pytest.raises(MissingDependencyError):
        add_instruments(p, rtg.moca, backup=False)
    assert p.last_import is None


def test_production_project_refused_before_anything() -> None:
    p = FakeProject(records=EXISTING, in_production=1)
    with pytest.raises(ProjectStatusError):
        add_instruments(p, inst.tmt, backup=False)
    assert p.last_import is None


def test_check_error_blocks_upload_before_any_read() -> None:
    bad = Instrument("bad", "bad_form", [{"field_name": "Bad Name!", "field_type": "text"}])
    p = FakeProject(records=EXISTING)
    with pytest.raises(RcolError, match="Bad Name"):
        add_instruments(p, bad, backup=False)
    assert p.last_import is None


def test_single_instrument_and_sequence_both_accepted() -> None:
    p = FakeProject(records=EXISTING)
    result = add_instruments(p, [inst.tmt], plan_only=True)
    assert result.forms_added == ["tmt"]


def test_str_summarises_the_upload(tmp_path) -> None:
    p = FakeProject(records=EXISTING)
    result = add_instruments(p, inst.tmt, backup_dir=tmp_path)
    text = str(result)
    assert "demographics" in text and "tmt" in text and str(result.project_backup) in text
    assert isinstance(result, UploadResult)
    assert isinstance(Discrepancy("a", "b", "c", "d"), Discrepancy)


def test_public_surface_is_exported_and_import_is_cheap() -> None:
    import subprocess
    import sys

    code = (
        "import sys, rcol;"
        "assert all(hasattr(rcol, n) for n in ('add_instruments','Instrument','UploadResult',"
        "'Discrepancy','connect','backup_dictionary','restore_dictionary','VerificationError',"
        "'RcolError'));"
        "assert not any(m in sys.modules for m in ('redcap','rcol.instruments','rcol.rtg'))"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_unexpected_import_exception_still_reports_state_and_chains(tmp_path) -> None:
    p = FakeProject(records=EXISTING, import_raises=ValueError("truncated json"))
    with pytest.raises(RcolError) as e:
        add_instruments(p, inst.tmt, backup_dir=tmp_path)
    assert e.value.__cause__ is p.import_raises
    note = str(e.value)
    assert "unchanged" in note and "demographics" in note
    assert "redcap_dictionary_" in note
    assert "nothing was uploaded" not in note.lower()


def test_unexpected_exception_with_failed_reexport_says_unknown(tmp_path) -> None:
    p = FakeProject(records=EXISTING, import_raises=ValueError("boom"))
    real = p.export_metadata
    calls = {"n": 0}

    def flaky(format_type="json"):
        calls["n"] += 1
        if calls["n"] > 2:
            raise RuntimeError("down")
        return real(format_type)

    p.export_metadata = flaky
    with pytest.raises(RcolError) as e:
        add_instruments(p, inst.tmt, backup_dir=tmp_path)
    assert e.value.__cause__ is p.import_raises
    note = str(e.value)
    assert "UNKNOWN" in note and "redcap_dictionary_" in note


def test_warnings_are_returned_not_raised() -> None:
    warn_inst = Instrument("w", "w_form", [{"field_name": "redcap_thing", "field_type": "text"}])
    p = FakeProject(records=EXISTING)
    result = add_instruments(p, warn_inst, backup=False)
    assert result.uploaded is True
    assert [(f.rule, f.field_name) for f in result.warnings] == [("name_redcap_prefix", "redcap_thing")]
    assert all(f.severity == "warning" for f in result.warnings)


def test_no_warnings_is_empty_list() -> None:
    p = FakeProject(records=EXISTING)
    assert add_instruments(p, inst.tmt, plan_only=True).warnings == []


def test_empty_instrument_list_refuses_before_any_call() -> None:
    p = FakeProject(records=EXISTING)
    with pytest.raises(RcolError, match="No instruments"):
        add_instruments(p, [], backup=False)
    assert p.last_import is None


class _ApplyThenRaise(FakeProject):
    """The POST reaches the server and applies, then the response fails."""

    transform = staticmethod(lambda records: records)

    def import_metadata(self, to_import, import_format="json"):
        self.last_import = self.transform(to_import)
        raise ReadTimeout()


def test_failed_import_that_applied_in_full_says_so(tmp_path) -> None:
    p = _ApplyThenRaise(records=EXISTING)
    with pytest.raises(RcolError) as e:
        add_instruments(p, inst.tmt, backup_dir=tmp_path)
    msg = str(e.value)
    assert "DID apply in full" in msg
    assert "tmt" in msg and "redcap_dictionary_" in msg


def test_failed_import_matching_neither_state_says_so(tmp_path) -> None:
    class Partial(_ApplyThenRaise):
        transform = staticmethod(lambda records: records[:-1] + [
            {**records[-1], "field_label": "something else"}])

    p = Partial(records=EXISTING)
    with pytest.raises(RcolError) as e:
        add_instruments(p, inst.tmt, backup_dir=tmp_path)
    msg = str(e.value)
    assert "matches neither" in msg
    assert "DID apply" not in msg and "unchanged" not in msg


def test_generated_names_warning_fires_on_the_upload_path() -> None:
    p = FakeProject(records=EXISTING)
    result = add_instruments(p, inst.bdi_ii, plan_only=True)
    assert [f.rule for f in result.warnings if f.rule == "generated_names"] == ["generated_names"]
    assert [f.instrument for f in result.warnings if f.rule == "generated_names"] == ["bdi_ii"]


def test_str_mentions_warnings_when_there_are_some() -> None:
    p = FakeProject(records=EXISTING)
    warn_inst = Instrument("w", "w_form", [{"field_name": "redcap_thing", "field_type": "text"}])
    text = str(add_instruments(p, warn_inst, plan_only=True))
    assert "warnings:     1 (see result.warnings)" in text
    assert "warnings" not in str(add_instruments(p, inst.tmt, plan_only=True))


@pytest.mark.parametrize(
    "bad",
    [[{"field_name": "a"}], [[{"field_name": "a"}]], "tmt", object()],
    ids=["list_of_dicts", "nested_list", "string", "object"],
)
def test_non_instrument_input_is_a_clear_error(bad) -> None:
    p = FakeProject(records=EXISTING)
    with pytest.raises(RcolError, match="Instrument") as exc:
        add_instruments(p, bad, plan_only=True)
    assert not isinstance(exc.value, AttributeError)
    assert p.last_import is None


def test_dataframe_input_is_a_clear_error() -> None:
    import pandas as pd

    with pytest.raises(RcolError, match="migration"):
        add_instruments(FakeProject(records=EXISTING), [pd.DataFrame()], plan_only=True)


def test_duplicate_instrument_names_do_not_leak_the_dedup_suffix() -> None:
    p = FakeProject(records=EXISTING)
    a = Instrument("fal", "fal_a", [{"field_name": "dup", "field_type": "text"}])
    b = Instrument("fal", "fal_b", [{"field_name": "dup", "field_type": "text"}])
    with pytest.raises(RcolError) as exc:
        add_instruments(p, [a, b], plan_only=True)
    assert "#" not in str(exc.value)
    assert "'fal'" in str(exc.value) or "  fal\n" in str(exc.value)
