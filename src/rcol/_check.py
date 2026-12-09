"""Offline checks over instrument field dictionaries.

``check()`` reports; it never refuses and never raises. Each rule emits
findings at a fixed severity, so a caller can decide what to do with them:
``error`` means REDCap would reject or silently corrupt the field,
``warning`` means the upload would work but is probably not what you meant.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import pandas as pd

from rcol.instrument import Instrument

MAX_NAME_LENGTH = 100
_NAME_RE = re.compile(r"[a-z][a-z0-9_]*")
_FLOAT_BOUND_RE = re.compile(r"-?\d+\.0")
_REFERENCE_RE = re.compile(r"\[([A-Za-z][A-Za-z0-9_]*)(?:\(\d+\))?\]")
_CHOICE_TYPES = {"radio", "dropdown", "checkbox"}
_GENERATED_NAMES_DETAIL = (
    "field names are generated at import time by `_slug()` in "
    "src/rcol/instruments.py, not written as literals; a change to the German "
    "label text silently changes the field name, so fix the generator rather "
    "than the individual names"
)


@dataclass(frozen=True)
class Finding:
    """One problem found by one rule in one field (or instrument)."""

    rule: str
    severity: Literal["error", "warning"]
    instrument: str
    field_name: str
    detail: str


def mangle(name: str) -> str:
    """What REDCap silently rewrites `name` to. Measured, see the spec."""
    name = name.lower().replace(" ", "_")
    name = "".join(c for c in name if c.isascii() and (c.isalnum() or c == "_"))
    return re.sub(r"_+", "_", name)


def discover() -> dict[str, Instrument]:
    """Module-level Instruments of rcol.instruments and rcol.rtg, keyed "rtg.moca"."""
    from rcol import instruments, rtg

    found: dict[str, Instrument] = {}
    for module in (instruments, rtg):
        base = module.__name__.rsplit(".", 1)[-1]
        for var, value in vars(module).items():
            if isinstance(value, Instrument):
                found[f"{base}.{var}"] = value
    return found


def _cell(row: Mapping, column: str) -> str:
    value = row.get(column, "")
    return "" if pd.isna(value) else str(value)


def _rows(inst: Instrument):
    """Yield (field_name, record) for every record with a non-empty name."""
    for row in inst.records():
        name = _cell(row, "field_name")
        if name:
            yield name, row


# --- per-instrument rules -------------------------------------------------


def rule_empty_field_name(key: str, inst: Instrument) -> list[Finding]:
    """A record with no field_name cannot be imported (error)."""
    return [
        Finding("empty_field_name", "error", key, "",
                f"record {i} has an empty field_name")
        for i, row in enumerate(inst.records(), start=1)
        if not _cell(row, "field_name")
    ]


def rule_form_name(key: str, inst: Instrument) -> list[Finding]:
    """A form name REDCap would rewrite or reject, one finding per instrument (error).

    Same charset and rejection rules as field names: a rewritten form name can
    land on an existing form and merge the new fields into it.
    """
    form = inst.form_name
    reasons = []
    if not form:
        reasons.append("is empty")
    else:
        fixed = mangle(form)
        if fixed != form:
            reasons.append(f"REDCap silently rewrites it to '{fixed}'")
        elif not _NAME_RE.fullmatch(form):
            reasons.append("must start with a lowercase letter and use only a-z, 0-9 and single underscores")
        if form[0].isdigit():
            reasons.append("starts with a digit")
        if form.endswith("_"):
            reasons.append("ends with an underscore")
        if len(form) > MAX_NAME_LENGTH:
            reasons.append(f"is {len(form)} characters (limit {MAX_NAME_LENGTH})")
    if not reasons:
        return []
    return [Finding("form_name", "error", key, "",
                    f"form_name {form!r}: " + "; ".join(reasons))]


def rule_name_charset(key: str, inst: Instrument) -> list[Finding]:
    """Names REDCap silently rewrites (error)."""
    out = []
    for name, _ in _rows(inst):
        if _NAME_RE.fullmatch(name) and "__" not in name:
            continue
        fixed = mangle(name)
        if fixed != name:
            detail = f"REDCap silently rewrites this name to '{fixed}'"
        else:
            detail = (
                "name must start with a lowercase letter and use only a-z, 0-9 "
                "and single underscores"
            )
        out.append(Finding("name_charset", "error", key, name, detail))
    return out


def rule_name_rejected(key: str, inst: Instrument) -> list[Finding]:
    """Names REDCap hard-rejects (error)."""
    out = []
    for name, row in _rows(inst):
        reasons = []
        if name[0].isdigit():
            reasons.append("starts with a digit")
        if name.endswith("_"):
            reasons.append("ends with an underscore")
        if len(name) > MAX_NAME_LENGTH:
            reasons.append(f"is {len(name)} characters (limit {MAX_NAME_LENGTH})")
        form = _cell(row, "form_name")
        if form and name == f"{form}_complete":
            reasons.append(f"collides with REDCap's '{form}_complete' status field")
        if reasons:
            out.append(Finding("name_rejected", "error", key, name,
                               "REDCap rejects this name: " + "; ".join(reasons)))
    return out


def rule_name_redcap_prefix(key: str, inst: Instrument) -> list[Finding]:
    """Names starting with redcap_ (warning)."""
    return [
        Finding("name_redcap_prefix", "warning", key, name,
                "accepted by REDCap, but indistinguishable from its own export columns")
        for name, _ in _rows(inst)
        if name.startswith("redcap_")
    ]


def rule_float_bounds(key: str, inst: Instrument) -> list[Finding]:
    """Validation bounds written like 5.0 (warning)."""
    out = []
    for name, row in _rows(inst):
        for column in ("text_validation_min", "text_validation_max"):
            value = _cell(row, column)
            if _FLOAT_BOUND_RE.fullmatch(value):
                out.append(Finding("float_bounds", "warning", key, name,
                                   f"{column} is '{value}'; write it as an integer"))
    return out


def rule_slider_min(key: str, inst: Instrument) -> list[Finding]:
    """A slider left without a minimum (warning).

    REDCap substitutes '0' for an empty ``text_validation_min`` on a slider, so
    the stored dictionary differs from the one rcol sent and ``verify_import``
    raises ``VerificationError`` AFTER the write has landed. Write the minimum
    out, even when it is 0.
    """
    out = []
    for name, row in _rows(inst):
        if _cell(row, "field_type") != "slider":
            continue
        if not _cell(row, "text_validation_min"):
            out.append(Finding("slider_min", "warning", key, name,
                               "slider has no text_validation_min; REDCap stores "
                               "'0' instead, which fails upload verification"))
    return out


def rule_choice_label_pipe(key: str, inst: Instrument) -> list[Finding]:
    """A literal | inside a choice label (error)."""
    out = []
    for name, row in _rows(inst):
        if _cell(row, "field_type") not in _CHOICE_TYPES:
            continue
        choices = _cell(row, "select_choices_or_calculations")
        if not choices.strip():
            continue
        # "|" separates choices, so a "|" inside a label leaves a fragment
        # with no "code, label" comma behind.
        for segment in choices.split("|"):
            if segment.strip() and "," not in segment:
                out.append(Finding(
                    "choice_label_pipe", "error", key, name,
                    f"'|' inside a choice label splits the option list "
                    f"(fragment: '{segment.strip()}')"))
    return out


# --- cross-instrument rules -----------------------------------------------


def rule_duplicate_field_names(instruments: Mapping[str, Instrument]) -> list[Finding]:
    """Field names are unique project-wide, not per form (error)."""
    owners: dict[str, list[str]] = defaultdict(list)
    for key, inst in instruments.items():
        for name, _ in _rows(inst):
            owners[name].append(key)
    out = []
    for name, keys in owners.items():
        if len(keys) > 1:
            for i, key in enumerate(keys):
                others = ", ".join(k for j, k in enumerate(keys) if j != i)
                out.append(Finding("duplicate_field_names", "error", key, name,
                                   f"field name is also defined in {others}"))
    return out


def rule_unresolved_references(instruments: Mapping[str, Instrument]) -> list[Finding]:
    """[token] not a field of the same instrument (warning)."""
    provider: dict[str, str] = {}
    for key, inst in instruments.items():
        for name, _ in _rows(inst):
            provider.setdefault(name, key)
    out = []
    for key, inst in instruments.items():
        own = {n for n, _ in _rows(inst)}
        for name, row in _rows(inst):
            text = f"{_cell(row, 'branching_logic')} {_cell(row, 'select_choices_or_calculations')}"
            for token in dict.fromkeys(_REFERENCE_RE.findall(text)):
                if token in own:
                    continue
                if token in provider:
                    where = f"provided by {provider[token]}"
                else:
                    where = "no instrument in the package provides it"
                out.append(Finding(
                    "unresolved_references", "warning", key, name,
                    f"[{token}] is not a field of this instrument; {where}"))
    return out


def rule_mangled_collision(instruments: Mapping[str, Instrument]) -> list[Finding]:
    """Distinct names identical after mangle() would merge in REDCap (error)."""
    groups: dict[str, dict[str, str]] = defaultdict(dict)  # mangled -> name -> key
    for key, inst in instruments.items():
        for name, _ in _rows(inst):
            groups[mangle(name)].setdefault(name, key)
    out = []
    for fixed, names in groups.items():
        if len(names) > 1:
            for name, key in names.items():
                others = ", ".join(n for n in names if n != name)
                out.append(Finding(
                    "mangled_collision", "error", key, name,
                    f"REDCap would merge this with {others} into '{fixed}'"))
    return out


def rule_generated_names(instruments: Mapping[str, Instrument]) -> list[Finding]:
    """rcol's bdi_ii builds its field names from label text (warning).

    Matched on the instrument itself, not on its dictionary key, because
    ``discover()`` keys it "instruments.bdi_ii" and ``add_instruments`` keys it
    "bdi_ii". The finding carries whichever key the caller used.
    """
    from rcol import instruments as catalogue  # lazy: imports PyCap

    return [Finding("generated_names", "warning", key, "", _GENERATED_NAMES_DETAIL)
            for key, inst in instruments.items() if inst == catalogue.bdi_ii]


_PER_INSTRUMENT: tuple[Callable[[str, Instrument], list[Finding]], ...] = (
    rule_empty_field_name,
    rule_form_name,
    rule_name_charset,
    rule_name_rejected,
    rule_name_redcap_prefix,
    rule_float_bounds,
    rule_slider_min,
    rule_choice_label_pipe,
)
_CROSS_INSTRUMENT: tuple[Callable[[Mapping[str, Instrument]], list[Finding]], ...] = (
    rule_duplicate_field_names,
    rule_unresolved_references,
    rule_mangled_collision,
    rule_generated_names,
)


def check(instruments: Mapping[str, Instrument] | None = None) -> list[Finding]:
    """Run every rule. Reports only; never raises on findings."""
    if instruments is None:
        instruments = discover()
    findings: list[Finding] = []
    for key, inst in instruments.items():
        for rule in _PER_INSTRUMENT:
            findings.extend(rule(key, inst))
    for rule in _CROSS_INSTRUMENT:
        findings.extend(rule(instruments))
    return findings


def format_findings(findings: Sequence[Finding]) -> str:
    """Render findings grouped by rule, then by instrument."""
    if not findings:
        return ""
    grouped: dict[str, dict[str, list[Finding]]] = {}
    for f in findings:
        grouped.setdefault(f.rule, {}).setdefault(f.instrument, []).append(f)
    lines: list[str] = []
    for rule, by_instrument in grouped.items():
        severity = next(iter(by_instrument.values()))[0].severity
        count = sum(len(v) for v in by_instrument.values())
        lines.append(f"[{severity}] {rule} ({count})")
        for instrument, items in by_instrument.items():
            lines.append(f"  {instrument}")
            for f in items:
                prefix = f"{f.field_name}: " if f.field_name else ""
                lines.append(f"    {prefix}{f.detail}")
    return "\n".join(lines)
