"""Tests for the offline instrument check."""

from __future__ import annotations

import pytest

from rcol import _check as check
from rcol.instrument import Instrument


def test_discover_finds_all_instruments() -> None:
    """discover() returns every Instrument, keyed module.variable."""
    found = check.discover()
    assert len(found) == 35
    assert "instruments.fal" in found and "rtg.moca" in found


def test_nothing_in_the_package_is_hard_rejected_by_redcap() -> None:
    """No leading digit, trailing underscore, >100 chars, or _complete collision."""
    assert [f for f in check.check() if f.rule == "name_rejected"] == []


def test_mangle_matches_the_measured_rewrites() -> None:
    """The exact pairs observed against the live server."""
    assert check.mangle("sexualitaet_ue_über") == "sexualitaet_ue_ber"
    assert check.mangle("bad name") == "bad_name"
    assert check.mangle("BadName") == "badname"
    assert check.mangle("bad-name") == "badname"
    assert check.mangle("a__b") == "a_b"


def test_no_two_names_collide_after_redcap_rewrites_them() -> None:
    """No two distinct package names merge after mangle()."""
    assert [f for f in check.check() if f.rule == "mangled_collision"] == []


def test_charset_flags_no_names_after_the_generator_fix() -> None:
    """Asserted 9 name_charset findings, all in bdi_ii, before the generator fix; now none."""
    assert [f for f in check.check() if f.rule == "name_charset"] == []


def test_charset_detail_names_what_redcap_would_rewrite_it_to() -> None:
    """The old umlaut example (bdi_ii_16_schlafstörungen) no longer reaches the rule."""
    assert not [f for f in check.check() if f.rule == "name_charset"]


def test_the_package_has_no_redcap_prefixed_names() -> None:
    """No field name starts with redcap_."""
    assert [f for f in check.check() if f.rule == "name_redcap_prefix"] == []


def test_no_choice_label_contains_a_pipe() -> None:
    """A pipe in a choice label would destroy the option list."""
    assert [f for f in check.check() if f.rule == "choice_label_pipe"] == []


def test_duplicate_field_names_across_instruments() -> None:
    """The five moca fields shared by instruments.moca and rtg.moca."""
    findings = [f for f in check.check() if f.rule == "duplicate_field_names"]
    assert {f.field_name for f in findings} == {
        "moca_abstraction", "moca_digits", "moca_fluency",
        "moca_letter_a", "moca_repetition",
    }


def test_unresolved_reference_names_the_provider() -> None:
    """The detail names the token and the instrument that provides it."""
    findings = [f for f in check.check() if f.rule == "unresolved_references"]
    instruments = {f.instrument for f in findings}
    assert len(instruments) == 20
    moca = next(f for f in findings if f.instrument == "rtg.moca")
    assert moca.field_name == "moca_age"          # the field that carries the reference
    assert "[dob]" in moca.detail                 # the token it cannot resolve
    assert "study_participant_information" in moca.detail


def test_float_bounds_flags_the_known_offenders() -> None:
    """Float-looking bounds are warnings."""
    findings = [f for f in check.check() if f.rule == "float_bounds"]
    assert findings and all(f.severity == "warning" for f in findings)


def test_generated_names_points_at_the_generator_not_the_symptom() -> None:
    """One finding on bdi_ii, naming the generator function."""
    findings = [f for f in check.check() if f.rule == "generated_names"]
    assert len(findings) == 1
    assert findings[0].instrument == "instruments.bdi_ii"
    assert "_slug" in findings[0].detail
    assert "instruments.py" in findings[0].detail


def test_format_findings_is_empty_string_for_no_findings() -> None:
    """No findings, no report."""
    assert check.format_findings([]) == ""


def _frame(*fields: tuple[str, str, str, str]) -> Instrument:
    """Build a minimal instrument from (field_name, form_name, field_type, choices).

    Every field in one call must share a form_name; an Instrument has exactly one.
    """
    form = fields[0][1]
    assert all(f[1] == form for f in fields)
    return Instrument(
        "x",
        form,
        [{"field_name": n, "field_type": t, "choices": c} for n, _, t, c in fields],
    )


def _one(rule: str, instruments: dict[str, Instrument]) -> list[check.Finding]:
    return [f for f in check.check(instruments) if f.rule == rule]


@pytest.mark.parametrize(
    "name",
    ["1abc", "abc_", "a" * 101, "demo_complete"],
    ids=["leading_digit", "trailing_underscore", "too_long", "complete_collision"],
)
def test_name_rejected_fires(name: str) -> None:
    """Each hard-rejected name shape is flagged as an error."""
    findings = _one("name_rejected", {"x.a": _frame((name, "demo", "text", ""))})
    assert len(findings) == 1
    assert findings[0].severity == "error"
    assert findings[0].field_name == name


def test_name_rejected_accepts_100_characters() -> None:
    """The limit is 100, so a 100-character name is fine."""
    assert _one("name_rejected", {"x.a": _frame(("a" * 100, "demo", "text", ""))}) == []


def test_name_redcap_prefix_fires() -> None:
    """A redcap_ prefix is flagged as a warning."""
    findings = _one("name_redcap_prefix", {"x.a": _frame(("redcap_x", "demo", "text", ""))})
    assert len(findings) == 1
    assert findings[0].severity == "warning"


def test_mangled_collision_fires() -> None:
    """Distinct names that mangle to the same name are an error."""
    findings = _one(
        "mangled_collision",
        {
            "x.a": _frame(("BadName", "a", "text", "")),
            "x.b": _frame(("badname", "b", "text", "")),
        },
    )
    assert {f.field_name for f in findings} == {"BadName", "badname"}
    assert all(f.severity == "error" for f in findings)


def test_choice_label_pipe_fires() -> None:
    """A pipe inside a choice label is an error."""
    findings = _one("choice_label_pipe", {"x.a": _frame(("q", "a", "radio", "1, a|b | 2, c"))})
    assert len(findings) == 1
    assert findings[0].severity == "error"


def test_choice_label_pipe_ignores_trailing_separator() -> None:
    """A trailing pipe leaves an empty segment, which is not a label pipe."""
    assert _one("choice_label_pipe", {"x.a": _frame(("q", "a", "radio", "1, a | 2, b |"))}) == []


def test_duplicate_field_names_within_one_instrument() -> None:
    """A name repeated inside a single instrument is still a duplicate."""
    findings = _one(
        "duplicate_field_names",
        {"x.a": _frame(("dup", "a", "text", ""), ("dup", "a", "text", ""))},
    )
    assert len(findings) == 2
    assert all(f.severity == "error" and f.field_name == "dup" for f in findings)


def test_bdi_ii_names_are_redcap_safe_after_the_generator_fix() -> None:
    """Measured: REDCap strips umlauts silently rather than rejecting them."""
    from rcol.instruments import bdi_ii
    names = bdi_ii.field_names()
    assert all(check.mangle(n) == n for n in names)
    assert "bdi_ii_16_schlafstoerungen" in names
    assert "bdi_ii_9_suizidgedanken_oder_wuensche" in names
    assert "bdi_ii_21_verlust_des_interesses_an_sexualitaet" in names
    assert len(set(names)) == len(names)
    assert max(len(n) for n in names) <= 100


def test_charset_detail_names_what_redcap_would_rewrite_it_to_for_a_bad_name() -> None:
    """The detail text carries the measured rewrite target."""
    findings = _one("name_charset", {"x.a": _frame(("Bad Name", "demo", "text", ""))})
    assert len(findings) == 1
    assert findings[0].detail == "REDCap silently rewrites this name to 'bad_name'"


def test_charset_fallback_detail_does_not_point_at_a_rule_that_stayed_silent() -> None:
    """'_abc' is not rewritten and not rejected; the detail must say what is wrong."""
    findings = _one("name_charset", {"x.a": _frame(("_abc", "demo", "text", ""))})
    assert len(findings) == 1
    assert "name_rejected" not in findings[0].detail
    assert "lowercase letter" in findings[0].detail


def test_form_name_that_redcap_rewrites_is_an_error() -> None:
    """mangle('Fragebogen Teil 1') is 'fragebogen_teil_1'; the form name must be checked too."""
    bad = Instrument("custom", "Fragebogen Teil 1", [{"field_name": "a", "field_type": "text"}])
    findings = _one("form_name", {"custom": bad})
    assert len(findings) == 1  # one per instrument
    assert findings[0].severity == "error"
    assert findings[0].instrument == "custom"
    assert "fragebogen_teil_1" in findings[0].detail


@pytest.mark.parametrize("form", ["1form", "form_", "_form", "", "a__b"])
def test_form_name_rejected_shapes_are_errors(form: str) -> None:
    bad = Instrument("custom", form, [{"field_name": "a", "field_type": "text"}])
    assert len(_one("form_name", {"custom": bad})) == 1


def test_clean_form_name_is_not_flagged() -> None:
    ok = Instrument("custom", "custom_form", [{"field_name": "a", "field_type": "text"}])
    assert _one("form_name", {"custom": ok}) == []


def test_blank_field_name_is_an_error() -> None:
    """A record with no field_name cannot import; no rule used to see it."""
    bad = Instrument("x", "demo", [{"field_name": "", "field_type": "text"}])
    findings = _one("empty_field_name", {"x": bad})
    assert len(findings) == 1
    assert findings[0].severity == "error"


def test_generated_names_fires_whatever_the_dictionary_key_is() -> None:
    """Matched on the instrument itself, not on its key, so uploads see it too."""
    from rcol import instruments

    findings = _one("generated_names", {"bdi_ii": instruments.bdi_ii})
    assert len(findings) == 1
    assert findings[0].instrument == "bdi_ii"


def test_slider_min_flags_an_empty_minimum() -> None:
    """A slider with no minimum: REDCap stores '0', which fails verification."""
    inst = Instrument(
        "s", "s",
        [{"field_name": "s_a", "field_type": "slider",
          "text_validation_min": "", "text_validation_max": "10"}],
    )
    findings = check.rule_slider_min("s", inst)
    assert len(findings) == 1
    assert findings[0].severity == "warning"
    assert findings[0].field_name == "s_a"
    assert "0" in findings[0].detail


def test_slider_min_is_set_on_every_shipped_slider() -> None:
    """No instrument rcol ships may leave a slider minimum empty."""
    assert [f for f in check.check() if f.rule == "slider_min"] == []
