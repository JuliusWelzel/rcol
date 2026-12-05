"""Tests for the offline instrument check."""

from __future__ import annotations

from rcol import check


def test_discover_finds_all_instruments() -> None:
    """discover() returns every instrument DataFrame, keyed module.variable."""
    found = check.discover()
    assert len(found) == 31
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


def test_charset_flags_the_umlaut_names() -> None:
    """Nine bdi_ii names are silently rewritten by REDCap."""
    findings = [f for f in check.check() if f.rule == "name_charset"]
    assert len(findings) == 9
    assert all(f.instrument == "instruments.bdi_ii" for f in findings)
    assert all(f.severity == "error" for f in findings)


def test_charset_detail_names_what_redcap_would_rewrite_it_to() -> None:
    """The researcher must be told the resulting name, not just that it is wrong."""
    findings = [f for f in check.check() if f.rule == "name_charset"]
    one = next(f for f in findings if f.field_name == "bdi_ii_16_schlafstörungen")
    assert "bdi_ii_16_schlafstrungen" in one.detail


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
    assert len(instruments) == 17
    moca = next(f for f in findings if f.instrument == "rtg.moca")
    assert moca.field_name == "moca_age"          # the field that carries the reference
    assert "[dob]" in moca.detail                 # the token it cannot resolve
    assert "study_participant_information" in moca.detail


def test_float_bounds_flags_the_known_offenders() -> None:
    """Float-looking bounds are warnings."""
    findings = [f for f in check.check() if f.rule == "float_bounds"]
    assert findings and all(f.severity == "warning" for f in findings)


def test_generated_names_points_at_the_generator_not_the_symptom() -> None:
    """One finding on bdi_ii, pointing at the generator line."""
    findings = [f for f in check.check() if f.rule == "generated_names"]
    assert len(findings) == 1
    assert findings[0].instrument == "instruments.bdi_ii"
    assert "instruments.py:903" in findings[0].detail


def test_format_findings_is_empty_string_for_no_findings() -> None:
    """No findings, no report."""
    assert check.format_findings([]) == ""
