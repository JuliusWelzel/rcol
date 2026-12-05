"""Tests validating all REDCap instrument templates."""

from __future__ import annotations

import pandas as pd
import pytest

from rcol import instruments as inst
from rcol import rtg
from rcol.instrument import Instrument
from rcol._check import check, format_findings

REQUIRED_COLUMNS = {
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
}


def _discover() -> dict[str, Instrument]:
    found: dict[str, Instrument] = {}
    for module in (inst, rtg):
        for name, value in vars(module).items():
            if isinstance(value, Instrument) and not name.startswith("_"):
                found[f"{module.__name__.rsplit('.', 1)[-1]}.{name}"] = value
    return found


INSTRUMENTS = _discover()


def test_instrument_count_canary() -> None:
    """Fail loudly if discovery silently stops finding instruments."""
    assert len(INSTRUMENTS) == 31


def test_ehi_form_name_differs_from_variable_name() -> None:
    """instruments.ehi is the one instrument whose form name is not its variable name."""
    assert inst.ehi.form_name == "edinburgh_handedness"


def test_rtg_moca_declares_its_dependency() -> None:
    """rtg.moca needs the dob field from another instrument."""
    assert "dob" in rtg.moca.requires


@pytest.mark.parametrize("name, instrument", INSTRUMENTS.items())
def test_concat_of_instruments_raises(name: str, instrument: Instrument) -> None:
    """The old destructive recipe, pd.concat([fal, ehi]) then import_metadata, must not work."""
    assert not isinstance(instrument, pd.DataFrame), f"'{name}' must not be a DataFrame"
    with pytest.raises(TypeError, match="cannot concatenate"):
        pd.concat([inst.fal, instrument])  # type: ignore[list-item]


@pytest.mark.parametrize("name, instrument", INSTRUMENTS.items())
def test_instrument_is_instrument(name: str, instrument: Instrument) -> None:
    """Ensure each instrument is an Instrument with at least one field."""

    assert isinstance(instrument, Instrument), f"'{name}' must be an Instrument"
    assert not instrument.df.empty, f"Instrument '{name}' must contain at least one field"


@pytest.mark.parametrize("name, instrument", INSTRUMENTS.items())
def test_instrument_has_required_columns(name: str, instrument: Instrument) -> None:
    """Validate the REDCap metadata columns are present."""

    missing = REQUIRED_COLUMNS.difference(instrument.df.columns)
    assert not missing, (
        f"Instrument '{name}' is missing required columns: "
        f"{', '.join(sorted(missing))}"
    )


@pytest.mark.parametrize("name, instrument", INSTRUMENTS.items())
def test_instrument_field_name_integrity(name: str, instrument: Instrument) -> None:
    """Check that field names are unique and non-empty."""

    dataframe = instrument.df
    assert dataframe["field_name"].notna().all(), (
        f"Instrument '{name}' contains empty field_name entries"
    )
    duplicates = dataframe[dataframe["field_name"].duplicated()]["field_name"].tolist()
    assert not duplicates, (
        f"Instrument '{name}' has duplicate field_name entries: "
        f"{', '.join(duplicates)}"
    )


def test_report_check_findings(capsys: pytest.CaptureFixture[str]) -> None:
    """Report REDCap rule violations without failing the build."""
    findings = check()
    if findings:
        with capsys.disabled():
            print("\n" + format_findings(findings))
    assert True


def test_rcol_exports_check() -> None:
    """The offline check and the package version are importable from rcol."""
    import rcol

    assert callable(rcol.check)
    assert isinstance(rcol.__version__, str)
