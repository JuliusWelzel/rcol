from __future__ import annotations

import json

import pytest
from conftest import FakeProject

from rcol._project import (
    assert_writable,
    backup_dictionary,
    connect,
    read_dictionary,
    record_id_field,
    restore_dictionary,
)
from rcol._schema import CANONICAL_COLUMNS
from rcol.errors import ProjectStatusError, RcolError, SchemaError, VerificationError

SOME_RECORDS = [
    {**dict.fromkeys(CANONICAL_COLUMNS, ""), "field_name": "record_id", "form_name": "fal",
     "field_type": "text", "field_label": "Größe / Gewicht"},
    {**dict.fromkeys(CANONICAL_COLUMNS, ""), "field_name": "größe_cm", "form_name": "fal",
     "field_type": "text", "field_label": "Körpergröße"},
]


def test_production_project_is_refused() -> None:
    p = FakeProject(in_production=1)
    with pytest.raises(ProjectStatusError, match="Online Designer"):
        assert_writable(p)


def test_unreadable_status_is_refused_naming_the_right() -> None:
    p = FakeProject(project_info_raises=True)
    with pytest.raises(ProjectStatusError, match="export_project_info"):
        assert_writable(p)


def test_longitudinal_is_refused_unless_allowed() -> None:
    p = FakeProject(is_longitudinal=True)
    with pytest.raises(ProjectStatusError):
        assert_writable(p)
    assert_writable(p, allow_longitudinal=True)


@pytest.mark.parametrize("flag", [1, "1", True])
def test_production_flag_spellings_are_all_refused(flag) -> None:
    with pytest.raises(ProjectStatusError, match="Online Designer"):
        assert_writable(FakeProject(in_production=flag), allow_longitudinal=True)


@pytest.mark.parametrize("flag", [0, "0", False])
def test_non_production_flag_spellings_are_writable(flag) -> None:
    assert_writable(FakeProject(in_production=flag))


def test_project_info_missing_in_production_key_is_refused() -> None:
    p = FakeProject()
    p.export_project_info = lambda: {"project_status": 0}  # wrong key: cannot tell
    with pytest.raises(ProjectStatusError, match="export_project_info"):
        assert_writable(p)


@pytest.mark.parametrize("flag", [None, "", "yes", 2])
def test_unrecognised_production_flag_is_refused(flag) -> None:
    with pytest.raises(ProjectStatusError, match="Online Designer"):
        assert_writable(FakeProject(in_production=flag))


@pytest.mark.parametrize("flag", [None, "", "yes"])
def test_unrecognised_longitudinal_flag_is_refused(flag) -> None:
    p = FakeProject()
    p.export_project_info = lambda: {"in_production": 0, "is_longitudinal": flag}
    with pytest.raises(ProjectStatusError, match="longitudinal"):
        assert_writable(p)


def test_missing_is_longitudinal_key_is_refused() -> None:
    p = FakeProject()
    p.export_project_info = lambda: {"in_production": 0}
    with pytest.raises(ProjectStatusError, match="export_project_info"):
        assert_writable(p, allow_longitudinal=True)


def test_development_project_is_writable() -> None:
    assert_writable(FakeProject())


def test_longitudinal_comes_from_project_info_not_the_memoised_attribute() -> None:
    p = FakeProject()
    p.is_longitudinal = True  # stale PyCap attribute; project info says otherwise
    p.export_project_info = lambda: {"in_production": 0, "is_longitudinal": 0}
    assert_writable(p)


def test_record_id_field_from_record_zero_and_empty_project() -> None:
    assert record_id_field([{"field_name": "record_id", "form_name": "fal"}]) == "record_id"
    assert record_id_field([]) is None


def test_record_id_field_is_positional_not_named() -> None:
    assert record_id_field([{"field_name": "subject"}, {"field_name": "record_id"}]) == "subject"


def test_read_dictionary_normalises() -> None:
    p = FakeProject(records=[{"field_name": "a", "form_name": "f"}])  # type: ignore[list-item]
    assert list(read_dictionary(p)[0]) == list(CANONICAL_COLUMNS)


def _scrambled(records):
    """Same records, keys in alphabetical order: what `jq -S` or sort_keys=True writes."""
    return [dict(sorted(r.items())) for r in records]


def test_backup_then_restore_round_trips(tmp_path) -> None:
    p = FakeProject(records=SOME_RECORDS)
    path = backup_dictionary(p, tmp_path)
    assert json.loads(path.read_text(encoding="utf-8")) == SOME_RECORDS
    assert "Körpergröße" in path.read_text(encoding="utf-8")  # readable, not \u-escaped
    assert restore_dictionary(p, path) == len(SOME_RECORDS)
    assert p.last_import == SOME_RECORDS


def test_restore_canonicalises_a_scrambled_backup(tmp_path) -> None:
    """REDCap reads the payload positionally, so key order is the wire contract."""
    path = tmp_path / "scrambled.json"
    path.write_text(json.dumps(_scrambled(SOME_RECORDS)), encoding="utf-8")
    assert list(json.loads(path.read_text())[0]) != list(CANONICAL_COLUMNS)  # fixture is scrambled
    p = FakeProject(records=SOME_RECORDS)
    restore_dictionary(p, path)
    assert [list(r) for r in p.last_import] == [list(CANONICAL_COLUMNS)] * len(SOME_RECORDS)


def test_restore_refuses_a_file_that_is_not_a_dictionary(tmp_path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(json.dumps([{**SOME_RECORDS[0], "bogus_column": "x"}]), encoding="utf-8")
    p = FakeProject(records=SOME_RECORDS)
    with pytest.raises(SchemaError):
        restore_dictionary(p, path)
    assert p.last_import is None


def test_restore_refuses_a_production_project(tmp_path) -> None:
    path = tmp_path / "b.json"
    path.write_text(json.dumps(SOME_RECORDS), encoding="utf-8")
    p = FakeProject(records=SOME_RECORDS, in_production=1)
    with pytest.raises(ProjectStatusError, match="Online Designer"):
        restore_dictionary(p, path)
    assert p.last_import is None


def test_restore_verifies_what_redcap_stored(tmp_path) -> None:
    """A tampered re-export (REDCap stored something else) must raise."""
    path = tmp_path / "b.json"
    path.write_text(json.dumps([{**SOME_RECORDS[0], "field_name": "Größe cm"}]), encoding="utf-8")
    p = FakeProject(records=SOME_RECORDS, mangle_on_import=True)
    with pytest.raises(VerificationError, match="difference"):
        restore_dictionary(p, path)


_ENV = ("REDCAP_API_URL", "RC_API_URL", "REDCAP_API_TOKEN", "RC_API_KEY")


def _clean_env(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)  # no .env here
    for name in _ENV:
        monkeypatch.delenv(name, raising=False)


def test_connect_without_env_names_both_spellings(monkeypatch, tmp_path) -> None:
    _clean_env(monkeypatch, tmp_path)
    with pytest.raises(RcolError, match=r"REDCAP_API_URL.*RC_API_URL"):
        connect()
    with pytest.raises(RcolError, match=r"REDCAP_API_TOKEN.*RC_API_KEY"):
        connect("https://example.test/api/")


def test_connect_falls_back_to_the_old_names(monkeypatch, tmp_path) -> None:
    _clean_env(monkeypatch, tmp_path)
    monkeypatch.setenv("RC_API_URL", "https://old.example.test/api/")
    monkeypatch.setenv("RC_API_KEY", "A" * 32)
    project = connect()
    assert project.url == "https://old.example.test/api/"
    assert project.token == "A" * 32


def test_connect_reads_dotenv_from_the_working_directory(monkeypatch, tmp_path) -> None:
    _clean_env(monkeypatch, tmp_path)
    (tmp_path / ".env").write_text(
        f"REDCAP_API_URL=https://dotenv.example.test/api/\nREDCAP_API_TOKEN={'C' * 32}\n"
    )
    try:
        project = connect()
    finally:  # load_dotenv writes into os.environ; monkeypatch did not set these
        for name in _ENV:
            monkeypatch.delenv(name, raising=False)
    assert project.url == "https://dotenv.example.test/api/"
    assert project.token == "C" * 32


def test_schema_error_is_an_rcol_error_and_a_value_error() -> None:
    assert issubclass(SchemaError, RcolError)
    assert issubclass(SchemaError, ValueError)


def test_fake_project_mangle_on_import_rewrites_field_names() -> None:
    p = FakeProject(mangle_on_import=True)
    p.import_metadata([{**SOME_RECORDS[0], "field_name": "Größe cm"}], import_format="json")
    assert p.export_metadata()[0]["field_name"] == "gre_cm"
    assert p.export_metadata()[0]["form_name"] == "fal"


def test_connect_prefers_the_new_names(monkeypatch, tmp_path) -> None:
    _clean_env(monkeypatch, tmp_path)
    monkeypatch.setenv("RC_API_URL", "https://old.example.test/api/")
    monkeypatch.setenv("RC_API_KEY", "A" * 32)
    monkeypatch.setenv("REDCAP_API_URL", "https://new.example.test/api/")
    monkeypatch.setenv("REDCAP_API_TOKEN", "B" * 32)
    project = connect()
    assert project.url == "https://new.example.test/api/"
    assert project.token == "B" * 32
