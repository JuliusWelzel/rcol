# rcol Additive Instrument Upload — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a researcher add rcol instruments to a REDCap project that already has instruments, without destroying anything that was already there.

**Architecture:** REDCap's Import Metadata API replaces the whole data dictionary, so rcol exports the current dictionary, merges new instruments into it in memory, and imports the union. The wire carries JSON — a `list[dict]` of records, PyCap's own default — and pandas is never on that path, so no DataFrame alignment step can invent or drop a column. Every record always carries all 18 canonical keys under REDCap's exact API names, in REDCap's order, because REDCap reads the payload **positionally** — measured, not assumed. An offline `check()` ships first as its own release; the upload, an `Instrument` dataclass and a deliberate break of the DataFrame API follow.

**Tech Stack:** Python 3.10+, pandas (user-facing `.df` accessor only), PyCap (wire, JSON), stdlib `json` and `dataclasses`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-03-rcol-additive-upload-design.md` — read its
**"Settled by measurement, 2026-12-05"** section first. Every REDCap behaviour below was
measured against a live server; raw report in
`docs/superpowers/specs/2026-12-05-redcap-probe-results.json`.

## Global Constraints

- `requires-python = ">=3.10"`. PEP 604 (`X | Y`) and PEP 585 (`list[str]`) are **encouraged** — 3.10 is the floor precisely so both work at runtime. Prefer them over `typing.Optional` / `typing.List`. CI matrix drops 3.8 and 3.9 and adds 3.14 (the dev venv is 3.14 and is currently untested). Also update: `pyproject.toml:9`, `uv.lock:3` (via `uv lock`), `.github/workflows/ci.yml:18`, and the README's "Python 3.8+" badge and "Python 3.8-3.13" line.
- No new runtime dependency. `pandas>=1.5.0`, `PyCap>=2.0.0` and `python-dotenv` are already declared.
- **KEY ORDER IS THE CONTRACT. MEASURED.** REDCap reads a `format=json` metadata payload **positionally**, not by key name — swapping `field_label` and `field_note` in the key order put each value in the other field. Emit all 18 keys, under REDCap's exact API names, in REDCap's order, on every record, always. Never omit a key (a 4-key record was rejected, REDCap having read the 4th key's value as the field type), never add one among them (an appended 19th was measured as ignored; that an *inserted* key shifts everything after it follows from positional parsing but was not probed directly), never reorder. The 18, in REDCap's order, are: `field_name`, `form_name`, `section_header`, `field_type`, `field_label`, `select_choices_or_calculations`, `field_note`, `text_validation_type_or_show_slider_number`, `text_validation_min`, `text_validation_max`, `identifier`, `branching_logic`, `required_field`, `custom_alignment`, `question_number`, `matrix_group_name`, `matrix_ranking`, `field_annotation`.
- **rcol's key 6 is named `choices`; REDCap's is `select_choices_or_calculations`.** **MEASURED:** a radio field sent with its options under `choices` imported with **no error** and came back with `select_choices_or_calculations` empty — the options were silently discarded. `_schema.normalise` renames it on the way out; the data files keep `choices`. This rename is mandatory and its failure mode is silent.
- Nothing on the wire is ever `NaN`, `None`, or a non-`str`. Every value is a `str`; a missing key becomes `""`.
- Never read project state from PyCap's memoised properties (`project.def_field`, `project.forms`, `project.metadata`) — they cache for the object's lifetime and `forms` is additionally `list(set(...))` and unordered. `import_metadata` does **not** invalidate them, and clearing `_metadata` is not enough: `_forms`, `_field_names` and `_def_field` cache independently. Derive everything from a fresh dictionary export, and construct a fresh `Project` after any import.
- `check()` reports; it never refuses and never fails the build. **`add_instruments()` refuses** — it raises on any finding of severity `error` before contacting REDCap, so nothing structurally invalid can reach the instance.
- **Field-name severities, from measurement.** REDCap **silently rewrites** malformed names rather than rejecting them (`bad name`→`bad_name`, `BadName`→`badname`, `bad-name`→`badname`, `a__b`→`a_b`, and non-ASCII **stripped**: `sexualitaet_ue_über`→`sexualitaet_ue_ber`). rcol's validator is therefore the only thing preventing a project whose field names are not the ones the researcher's code refers to.
  - `error`, because REDCap rewrites it silently: anything outside `^[a-z][a-z0-9_]*$`, non-ASCII included, and any `__` run.
  - `error`, because REDCap hard-rejects it: a leading digit, a trailing underscore, a `<form>_complete` collision, over **100** characters.
  - `error`: a project-wide duplicate field name. **Not probed** — REDCap's own behaviour here is unmeasured, so `check()` refuses rather than relying on the server. Unlike the rules above, this severity is a choice, not a measurement.
  - `warning`: a `redcap_` prefix. Measured as **accepted verbatim** — it is indistinguishable from REDCap's own export columns, but it must not block an upload.
  - **Dropped entirely: the 26-character rule.** Measured — 26, 27, 30, 40, 64 and 100 all accepted verbatim, 101 rejected. The real limit is 100, and rcol's longest name is 46. All 22 names previously flagged are fine.
  - **Dropped entirely: the reserved-word rule.** `new`, `class` and `submit` were all accepted verbatim on this server.
- **Labels stay German.** Only `field_name` and `form_name` are character-constrained. `field_label`, `section_header` and `field_note` are free UTF-8 and nothing validates them; the 26 labels with umlauts are correct as they stand and must not be touched. One real constraint: a literal `|` inside a *choice label* breaks the choice list, since `|` is the separator — `check()` lints for it.
- Tests are pytest only, no network, no mocking library unless a task adds one deliberately. Match the existing style in `tests/test_templates.py`: `from __future__ import annotations`, type hints on test signatures, one-line docstrings, `@pytest.mark.parametrize`.
- Test command: `uv run --with pytest pytest`.

## Release boundary

- **Tasks 1, 2, 2A and 2B ship as 0.0.9.** `check()`, the bdi_ii generator fix and the pre-commit hooks. No `Instrument`, no upload. The only break is the nine bdi_ii field names, which REDCap was already rewriting.
- **Tasks 3–9 ship as 1.0.0.** The upload, the `Instrument` class and the deliberate API break.

## Review Focus

Input classes the spec implies that no task's happy path exercises. Each is pinned to a test in the task that owns the code.

1. **German text through the JSON round-trip.** (Labels only — field *names* with umlauts are an error, see Task 1.) Labels and choices contain umlauts and `ß`. `json.dumps` escapes them as `\uXXXX`, which is lossless — the test exists to prove it stays lossless, since a mis-decode rewrites text the user never asked to touch. → Task 3.
2. **Values containing embedded newlines.** 16 shipped values have them, including a multi-line `calc` under key `choices` in `rtg.aachener_aphasia_test`. They must survive normalisation byte-identical. → Task 3.
3. **The `choices` → `select_choices_or_calculations` rename.** Every radio, dropdown and checkbox in the package depends on it, and the failure mode is silent option loss, not an error. → Task 3.
4. **An empty project.** A brand-new project's export has a header and no data rows, or is empty. Merging into it must work and must let `fal`'s `record_id` become field 1 of form 1. → Task 7.
5. **An exported record carrying a key that is not one of the 18.** A REDCap upgrade adding a column must refuse loudly and name the key, never silently drop it. → Task 3.

---

## Task 1: Offline check rules

**Files:**
- Create: `src/rcol/_check.py`
- Test: `tests/test_check.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `Finding` (frozen dataclass with `rule: str`, `severity: Literal["error", "warning"]`, `instrument: str`, `field_name: str`, `detail: str`), `discover() -> dict[str, pd.DataFrame]`, `check(instruments: Mapping[str, pd.DataFrame] | None = None) -> list[Finding]`, `format_findings(findings: Sequence[Finding]) -> str`.

`discover()` returns the module-level DataFrames of `rcol.instruments` and `rcol.rtg`, keyed `"instruments.fal"`, `"rtg.moca"`. `check(None)` calls `discover()`.

Nine rules, each a module-level function, each emitting findings at a fixed severity. **Severity is the contract with Task 8:** `add_instruments()` raises on any `error` and uploads through any `warning`.

Per-instrument:
- `rule_name_charset` — **error** — not `re.fullmatch(r"[a-z][a-z0-9_]*", name)`, or containing a `__` run. REDCap **silently rewrites** every one of these rather than rejecting it, so this rule is the only thing that catches them. The detail must state what REDCap would rewrite the name to, computed by `mangle()` below.
- `rule_name_rejected` — **error** — a leading digit, a trailing underscore, over **100** characters, or a `<form>_complete` collision. REDCap hard-rejects each of these with a named error, so the upload would fail anyway; catching it offline turns a server round-trip into an instant message.
- `rule_name_redcap_prefix` — **warning** — starting with `redcap_`. Measured as accepted verbatim, but indistinguishable from REDCap's own export columns.
- `rule_float_bounds` — **warning** — `text_validation_min`/`text_validation_max` matching `^-?\d+\.0$`.
- `rule_choice_label_pipe` — **error** — a literal `|` inside a *choice label* (the text after the first comma of a choice). `|` is the choice separator, so one in a label destroys the option list.

Also in `check.py`, used by `rule_name_charset`'s detail and by its tests:

```python
def mangle(name: str) -> str:
    """What REDCap silently rewrites `name` to. Measured, see the spec."""
    name = name.lower().replace(" ", "_")
    name = "".join(c for c in name if c.isascii() and (c.isalnum() or c == "_"))
    return re.sub(r"_+", "_", name)
```

Cross-instrument, taking the whole mapping:
- `rule_duplicate_field_names` — **error** — REDCap field names are unique project-wide, not per-form.
- `rule_unresolved_references` — **warning** — a `[token]` in `branching_logic` or `choices` that is not a field of the same instrument; the detail names the instrument that does provide it, or says nothing in the package does. It is a warning here because `merge()` resolves it against the live project, where the dependency may already exist.
- `rule_mangled_collision` — **error** — two field names that are distinct in the package but identical after `mangle()`. Measured as zero in the package today, but the rule must exist: such a pair would silently merge into one REDCap field, and no other rule would see it.
- `rule_generated_names` — **warning** — flags `instruments.bdi_ii` specifically, whose field names are generated at import time from German label text at `src/rcol/instruments.py:903` rather than written as literals. Nine of its 21 names are silently rewritten by REDCap today; the detail points at the generator, not the symptom.

- [ ] **Step 1: Write the failing tests**

```python
def test_discover_finds_all_instruments() -> None:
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
    assert [f for f in check.check() if f.rule == "mangled_collision"] == []

def test_charset_flags_the_umlaut_names() -> None:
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
    assert [f for f in check.check() if f.rule == "name_redcap_prefix"] == []

def test_no_choice_label_contains_a_pipe() -> None:
    assert [f for f in check.check() if f.rule == "choice_label_pipe"] == []

def test_duplicate_field_names_across_instruments() -> None:
    findings = [f for f in check.check() if f.rule == "duplicate_field_names"]
    assert {f.field_name for f in findings} == {
        "moca_abstraction", "moca_digits", "moca_fluency",
        "moca_letter_a", "moca_repetition",
    }

def test_unresolved_reference_names_the_provider() -> None:
    findings = [f for f in check.check() if f.rule == "unresolved_references"]
    instruments = {f.instrument for f in findings}
    assert len(instruments) == 17
    moca = next(f for f in findings if f.instrument == "rtg.moca")
    assert moca.field_name == "moca_age"          # the field that carries the reference
    assert "[dob]" in moca.detail                 # the token it cannot resolve
    assert "study_participant_information" in moca.detail

def test_float_bounds_flags_the_known_offenders() -> None:
    findings = [f for f in check.check() if f.rule == "float_bounds"]
    assert findings and all(f.severity == "warning" for f in findings)

def test_generated_names_points_at_the_generator_not_the_symptom() -> None:
    findings = [f for f in check.check() if f.rule == "generated_names"]
    assert len(findings) == 1
    assert findings[0].instrument == "instruments.bdi_ii"
    assert "instruments.py:903" in findings[0].detail

def test_format_findings_is_empty_string_for_no_findings() -> None:
    assert check.format_findings([]) == ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run --with pytest pytest tests/test_check.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'rcol._check'`

- [ ] **Step 3: Implement `src/rcol/_check.py`**

Group `format_findings` output by rule, then by instrument, so one run reads as a report rather than a list. The reference rule scans both `branching_logic` and `choices`, because `calc` fields carry their expression in `choices`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run --with pytest pytest tests/test_check.py -v`
Expected: PASS (13 tests)

- [ ] **Step 5: Commit**

```bash
git add src/rcol/_check.py tests/test_check.py
git commit -m "feat: add offline instrument check"
```

---

## Task 2: Ship the check — reporting test, export, release 0.0.9

**Files:**
- Create: `src/rcol/__init__.py` (currently 0 bytes)
- Modify: `tests/test_templates.py`, `pyproject.toml`, `CHANGELOG.md`
- Test: `tests/test_templates.py`

**Interfaces:**
- Consumes: `rcol._check.check`, `rcol._check.format_findings` from Task 1.
- Produces: `rcol.check` (the **function**), `rcol.Finding`, `rcol.format_findings`, `rcol.mangle`, `rcol.__version__` importable from the `rcol` top level.

The module is `rcol/_check.py`, private; the public name `rcol.check` is the function. They cannot share a name — see the ruling in the ledger.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_templates.py` a test that always passes but prints the report, so findings are visible in CI without breaking the build:

```python
def test_report_check_findings(capsys: pytest.CaptureFixture[str]) -> None:
    """Report REDCap rule violations without failing the build."""
    findings = check()
    if findings:
        with capsys.disabled():
            print("\n" + format_findings(findings))
    assert True
```

And a test that the top-level export exists:

```python
def test_rcol_exports_check() -> None:
    import rcol
    assert callable(rcol.check)
    assert isinstance(rcol.__version__, str)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run --with pytest pytest tests/test_templates.py -v`
Expected: FAIL — `AttributeError`/`ImportError` on `rcol.check`. (`test_report_check_findings` passes trivially even before the implementation, because it asserts `True` by design; only the export test is a meaningful RED.)

- [ ] **Step 3: Implement the export and bump the version**

Write `src/rcol/__init__.py` re-exporting `check`, `Finding`, `format_findings`, `mangle` and `__version__ = "0.0.9"`. **This task also owns the Python floor bump** named in Global Constraints, which no other task claimed: set `requires-python = ">=3.10"` in `pyproject.toml`, regenerate `uv.lock` with `uv lock`, change the CI matrix in `.github/workflows/ci.yml:19` to `["3.10", "3.11", "3.12", "3.13", "3.14"]`, and update the README's "Python 3.8+" badge and its "Python 3.8-3.13" line. It must not import `rcol.instruments`, `rcol.rtg` or `redcap` at module level — `check.discover()` imports them lazily inside the function body. Set `version = "0.0.9"` in `pyproject.toml` and add a CHANGELOG entry naming what the check reports.

- [ ] **Step 4: Run the full suite**

Run: `uv run --with pytest pytest -v`
Expected: PASS, with the findings report printed

- [ ] **Step 5: Commit**

```bash
git add src/rcol/__init__.py tests/test_templates.py pyproject.toml uv.lock .github/workflows/ci.yml README.md CHANGELOG.md
git commit -m "feat: report instrument check findings in CI (0.0.9)

Also raise the Python floor to 3.10, which PEP 604 syntax requires."
```

---

## Task 2A: Fix the bdi_ii field-name generator

**Files:**
- Modify: `src/rcol/instruments.py:900-905` (the `bdi_ii_data` comprehension)
- Test: `tests/test_check.py`

**Interfaces:**
- Consumes: nothing.
- Produces: nine renamed `instruments.bdi_ii` field names. No signature changes.

`src/rcol/instruments.py:903` builds field names from German label text with
`.lower().replace(" ", "_")` and nothing else, so nine of the 21 names reach REDCap
carrying umlauts and one a hyphen. REDCap **silently strips** them (measured):
`bdi_ii_16_schlafstörungen` is stored as `bdi_ii_16_schlafstrungen`. This task makes
the package emit the names it claims to emit.

Replace the inline expression with a module-level helper:

```python
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
                          "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"})

def _slug(label: str) -> str:
    """A REDCap-safe field-name fragment from German label text."""
```

Lowercase, translate `_UMLAUTS`, spaces to `_`, drop every remaining character
outside `[a-z0-9_]`, collapse `_` runs, strip leading and trailing `_`.

**This renames fields in projects that already collect BDI-II data.** Those projects
hold REDCap's stripped names (`bdi_ii_16_schlafstrungen`), never the package's, so
they are already inconsistent with rcol; this makes them consistent. Say so in
`CHANGELOG.md` under a **Breaking** heading, listing all nine old → new pairs.

- [ ] **Step 1: Write the failing test**

```python
def test_bdi_ii_names_are_redcap_safe_after_the_generator_fix() -> None:
    """Measured: REDCap strips umlauts silently rather than rejecting them."""
    from rcol.instruments import bdi_ii
    names = list(bdi_ii["field_name"])
    assert all(check.mangle(n) == n for n in names)
    assert "bdi_ii_16_schlafstoerungen" in names
    assert "bdi_ii_9_suizidgedanken_oder_wuensche" in names
    assert "bdi_ii_21_verlust_des_interesses_an_sexualitaet" in names
    assert len(set(names)) == len(names)
    assert max(len(n) for n in names) <= 100
```

- [ ] **Step 2: Run it to verify it fails**

Run: `uv run --with pytest pytest tests/test_check.py -k bdi_ii -v`
Expected: FAIL — the names still carry umlauts.

- [ ] **Step 3: Implement `_slug` and use it at `instruments.py:903`**

- [ ] **Step 4: Run the whole suite**

Run: `uv run --with pytest pytest`
Expected: PASS. `test_charset_detail_names_what_redcap_would_rewrite_it_to` in Task 1
asserts on `bdi_ii_16_schlafstörungen`; update it to assert `check.check()` now
reports **no** `name_charset` findings at all, which is the point of this task.

- [ ] **Step 5: Commit**

```bash
git add src/rcol/instruments.py tests/test_check.py CHANGELOG.md
git commit -m "fix!: generate REDCap-safe bdi_ii field names

REDCap silently strips umlauts from field names rather than rejecting
them, so nine bdi_ii fields have been stored under names the package
never used. Transliterate instead."
```

---

## Task 2B: pre-commit hooks that warn and never block

**Files:**
- Create: `.pre-commit-config.yaml`, `scripts/rcol_check_hook.py`
- Modify: `pyproject.toml` (dev dependency group), `docs/setup/index.md`
- Test: `tests/test_hook.py`

**Interfaces:**
- Consumes: `rcol._check` (the module, for monkeypatching) and `rcol.check` / `rcol.format_findings` (the public functions) from Tasks 1–2.
- Produces: `main(argv: Sequence[str] | None = None) -> int` in `scripts/rcol_check_hook.py`, **always returning 0**.

The hook reports; it never fails a commit. A researcher mid-edit must not be blocked by
a finding in an instrument they are not touching, and `check()`'s own contract is that
it reports and never refuses. `add_instruments()` is where errors stop things.

```yaml
repos:
  - repo: local
    hooks:
      - id: rcol-check
        name: rcol check (warnings only, never blocks)
        entry: python scripts/rcol_check_hook.py
        language: system
        pass_filenames: false
        always_run: true
        verbose: true
```

`verbose: true` is load-bearing: without it pre-commit hides a passing hook's output,
and since this hook always passes, its report would never be seen.

Also add the standard hygiene hooks from `pre-commit/pre-commit-hooks` —
`trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-merge-conflict`,
`check-added-large-files` — pinned to `v5.0.0`. Those may fail; only `rcol-check` is
warn-only. Add `pre-commit>=3.5` to the `[dependency-groups] dev` list.

- [ ] **Step 1: Write the failing tests**

```python
def test_hook_returns_zero_even_with_findings(capsys) -> None:
    """The hook must never block a commit, whatever check() reports."""
    assert hook.main([]) == 0

def test_hook_prints_its_report(capsys) -> None:
    hook.main([])
    out = capsys.readouterr().out
    assert "rcol check" in out

def test_hook_returns_zero_when_check_raises(monkeypatch, capsys) -> None:
    """A broken check must not make the repo uncommittable."""
    monkeypatch.setattr(hook._check, "check", lambda *a, **k: 1 / 0)
    assert hook.main([]) == 0
    assert "could not run" in capsys.readouterr().out

def test_config_marks_the_rcol_hook_verbose_and_never_failing() -> None:
    import yaml
    cfg = yaml.safe_load(Path(".pre-commit-config.yaml").read_text(encoding="utf-8"))
    local = next(r for r in cfg["repos"] if r["repo"] == "local")
    h = next(x for x in local["hooks"] if x["id"] == "rcol-check")
    assert h["verbose"] is True and h["always_run"] is True
```

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run --with pytest --with pyyaml pytest tests/test_hook.py -v`
Expected: FAIL — `No module named 'scripts.rcol_check_hook'`

- [ ] **Step 3: Implement the hook and the config**

`main` prints a one-line header, then `format_findings(check())`, then a count of
errors and warnings. Wrap the whole body in `try/except Exception` and print
`"rcol check could not run: <exc>"` on failure — still returning 0.

- [ ] **Step 4: Run the tests, then the hook itself**

Run: `uv run --with pytest --with pyyaml pytest tests/test_hook.py -v`
Expected: PASS

Run: `uv run --with pre-commit pre-commit run --all-files`
Expected: `rcol-check` passes and its report is visible in the output.

- [ ] **Step 5: Commit**

```bash
git add .pre-commit-config.yaml scripts/rcol_check_hook.py tests/test_hook.py pyproject.toml docs/setup/index.md
git commit -m "chore: add pre-commit hooks; rcol check warns without blocking"
```

---

## Task 3: Canonical schema and the JSON wire path

**Files:**
- Create: `src/rcol/_schema.py`
- Test: `tests/test_schema.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `CANONICAL_COLUMNS: tuple[str, ...]` (the 18 names, REDCap order, as in Global Constraints), `ALIASES: dict[str, str]` (`{"choices": "select_choices_or_calculations"}`), `normalise(record: Mapping[str, object]) -> dict[str, str]`, `normalise_all(records: Iterable[Mapping[str, object]]) -> list[dict[str, str]]`, `frame_to_records(df: pd.DataFrame, form_name: str | None = None) -> list[dict[str, str]]`, and `SchemaError`.

`normalise` applies `ALIASES`, raises `SchemaError` naming any key that is still not one of the 18, fills every missing key with `""`, stringifies every value (`None` and `NaN` become `""`), and returns a dict whose keys are in canonical order. `frame_to_records` maps a DataFrame through `normalise`; when `form_name` is given it overwrites `form_name` on every record. There is no CSV anywhere in this module — `json.dumps` is the only serialiser, and PyCap applies it.

- [ ] **Step 1: Write the failing tests**

```python
import json
import pytest
from rcol import _schema

BASE = {"field_name": "f1", "form_name": "frm", "field_type": "radio"}

def test_normalise_fills_all_eighteen_keys_in_canonical_order() -> None:
    rec = _schema.normalise(BASE)
    assert list(rec) == list(_schema.CANONICAL_COLUMNS)
    assert rec["section_header"] == ""

def test_choices_is_renamed_to_the_redcap_key() -> None:
    rec = _schema.normalise({**BASE, "choices": "1, ja | 2, nein"})
    assert rec["select_choices_or_calculations"] == "1, ja | 2, nein"
    assert "choices" not in rec

def test_german_text_survives_a_json_round_trip() -> None:
    rec = _schema.normalise({**BASE, "field_label": "Müdigkeit oder Erschöpfung"})
    assert json.loads(json.dumps([rec]))[0]["field_label"] == "Müdigkeit oder Erschöpfung"

def test_embedded_newlines_survive_a_json_round_trip() -> None:
    calc = "round(\n  datediff([a],[b],'y')\n)"
    rec = _schema.normalise({**BASE, "field_type": "calc", "choices": calc})
    assert json.loads(json.dumps([rec]))[0]["select_choices_or_calculations"] == calc

def test_unknown_key_raises_naming_it() -> None:
    with pytest.raises(_schema.SchemaError, match="field_comment"):
        _schema.normalise({**BASE, "field_comment": "x"})

def test_none_and_nan_become_empty_strings() -> None:
    import math
    rec = _schema.normalise({**BASE, "field_note": None, "text_validation_min": math.nan})
    assert rec["field_note"] == "" and rec["text_validation_min"] == ""

def test_numeric_bounds_are_not_floatified() -> None:
    rec = _schema.normalise({**BASE, "text_validation_min": 0, "text_validation_max": 120})
    assert rec["text_validation_min"] == "0" and rec["text_validation_max"] == "120"

def test_frame_to_records_forces_form_name_and_renames_choices() -> None:
    import pandas as pd
    from rcol.instruments import fal_data
    recs = _schema.frame_to_records(pd.DataFrame(fal_data), form_name="fal_t2")
    assert all(list(r) == list(_schema.CANONICAL_COLUMNS) for r in recs)
    assert all(isinstance(v, str) for r in recs for v in r.values())
    assert {r["form_name"] for r in recs} == {"fal_t2"}

def test_the_whole_package_normalises_without_raising() -> None:
    """Every shipped instrument must pass the wire normaliser.

    Written against the raw `_data` lists, not the module-level names, so that
    Task 5 converting those names to `Instrument` objects does not break it.
    """
    from rcol import instruments, rtg
    datas = [v for m in (instruments, rtg) for k, v in vars(m).items()
             if k.endswith("_data") and isinstance(v, list)]
    assert len(datas) == 31
    for data in datas:
        _schema.normalise_all(data)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run --with pytest pytest tests/test_schema.py -v`
Expected: FAIL — `No module named 'rcol._schema'`

- [ ] **Step 3: Implement `src/rcol/_schema.py`**

Stringify integers and floats without a `float` detour, so `0` stays `"0"` and not `"0.0"`. Detect `NaN` with `x != x` rather than importing numpy.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run --with pytest pytest tests/test_schema.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/rcol/_schema.py tests/test_schema.py
git commit -m "feat: add canonical schema and JSON record normaliser"
```

---

## Task 4: The Instrument class

**Files:**
- Create: `src/rcol/instrument.py`
- Test: `tests/test_instrument.py`

**Interfaces:**
- Consumes: `rcol._schema.CANONICAL_COLUMNS`, `normalise`, `SchemaError` from Task 3.
- Produces: `Instrument`, a **frozen dataclass** — `Instrument(name: str, form_name: str, fields: Sequence[Mapping[str, object]], requires: Sequence[str] = ())` with fields `name`, `form_name`, `fields`, `requires: tuple[str, ...]`, a cached property `df -> pd.DataFrame`, and methods `records() -> list[dict[str, str]]`, `field_names() -> list[str]`, `has_record_id() -> bool`, `rename_form(new_form_name: str) -> Instrument`, `__len__`, `__repr__`, `_repr_html_`.

`@dataclass(frozen=True)`, so `rename_form` is `dataclasses.replace(self, form_name=...)` and mutation is impossible by construction. `fields` is normalised once in `__post_init__` and stored as a tuple, so `records()` is a cheap copy and `df` is built from the same records — one source of truth, no second code path to drift. `form_name` is authoritative: it is written onto every record regardless of what the dicts carry. The constructor validates *structure* (`SchemaError` on an unknown key) but **not field names** — `check()` owns those, and validating here would make the package unimportable, since `instruments.py:903` generates nine invalid `bdi_ii` names at import time.

- [ ] **Step 1: Write the failing tests**

```python
FIELDS = [{"field_name": "x_a", "form_name": "wrong", "field_type": "text",
           "field_label": "A", "choices": ""}]

def test_form_name_is_authoritative() -> None:
    inst = Instrument("x", "x_form", FIELDS)
    assert {r["form_name"] for r in inst.records()} == {"x_form"}
    assert set(inst.df["form_name"]) == {"x_form"}

def test_records_are_canonical_width_and_all_strings() -> None:
    inst = Instrument("x", "x_form", FIELDS)
    assert all(len(r) == 18 and all(isinstance(v, str) for v in r.values())
               for r in inst.records())

def test_rename_form_returns_new_and_does_not_mutate() -> None:
    inst = Instrument("x", "x_form", FIELDS)
    other = inst.rename_form("x_t2")
    assert other.form_name == "x_t2" and inst.form_name == "x_form"
    assert other is not inst

def test_instrument_is_frozen() -> None:
    import dataclasses
    with pytest.raises(dataclasses.FrozenInstanceError):
        Instrument("x", "x_form", FIELDS).form_name = "nope"

def test_constructor_accepts_the_packages_own_umlaut_names() -> None:
    Instrument("b", "b", [{"field_name": "bdi_ii_16_schlafstörungen"}])

def test_has_record_id() -> None:
    assert Instrument("f", "f", [{"field_name": "record_id"}]).has_record_id()
    assert not Instrument("x", "x", FIELDS).has_record_id()

def test_df_is_a_dataframe_with_the_18_columns() -> None:
    df = Instrument("x", "x_form", FIELDS).df
    assert isinstance(df, pd.DataFrame)
    assert list(df.columns) == list(CANONICAL_COLUMNS)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run --with pytest pytest tests/test_instrument.py -v`
Expected: FAIL — `No module named 'rcol.instrument'`

- [ ] **Step 3: Implement `src/rcol/instrument.py`**

`__post_init__` on a frozen dataclass must use `object.__setattr__`. `df` is built from `records()` so the two can never disagree; mark it `functools.cached_property` — which needs `eq=True, frozen=True` and a `__dict__`, so declare `fields` as a tuple and set `unsafe_hash=False`. `_repr_html_` delegates to `self.df._repr_html_()` so notebooks keep rendering the table.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run --with pytest pytest tests/test_instrument.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/rcol/instrument.py tests/test_instrument.py
git commit -m "feat: add Instrument class"
```

---

## Task 5: Convert the 31 instruments, and the tests that find them

**Files:**
- Modify: `src/rcol/instruments.py` (the 6 `pd.DataFrame(...)` lines), `src/rcol/rtg.py` (the 25 `pd.DataFrame(...)` lines), `tests/test_templates.py`, `src/rcol/_check.py`
- Test: `tests/test_templates.py`

**Interfaces:**
- Consumes: `Instrument` from Task 4.
- Produces: all 31 module-level names are `Instrument` objects. `check.discover()` returns `dict[str, Instrument]` and its rules read `inst.records()`.
- **Verification for this task is the whole suite**, not `tests/test_check.py` alone: this is the task that changes what every module-level name *is*, so `uv run --with pytest pytest` must pass end to end before it is committed.

The `_data` literals are untouched. Each `<name> = pd.DataFrame(<name>_data)` becomes `<name> = Instrument("<name>", "<form_name>", <name>_data, requires=[...])`. `instruments.ehi` takes `form_name="edinburgh_handedness"`. The 17 rtg instruments listed in the spec take their `requires`; everything else takes the default.

**This is the deliberate break.** `pd.concat([fal, ehi])` now raises, which is the point: it reaches researchers with a destructive `upload_instruments.py` saved on disk.

- [ ] **Step 1: Write the failing tests**

Replace the discovery block in `tests/test_templates.py` with `isinstance(value, Instrument)`, add a count canary, and adapt the three existing tests to read `instrument.df`:

```python
def test_instrument_count_canary() -> None:
    """Fail loudly if discovery silently stops finding instruments."""
    assert len(INSTRUMENTS) == 31

def test_ehi_form_name_differs_from_variable_name() -> None:
    assert inst.ehi.form_name == "edinburgh_handedness"

def test_rtg_moca_declares_its_dependency() -> None:
    assert "dob" in rtg.moca.requires

def test_concat_of_instruments_raises() -> None:
    """The old destructive recipe must not silently work."""
    with pytest.raises(TypeError):
        pd.concat([inst.fal, inst.ehi])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run --with pytest pytest tests/test_templates.py -v`
Expected: FAIL — discovery finds 0 instruments, canary fails

- [ ] **Step 3: Convert the 31 construction lines and update `check.discover()`**

Mechanical: 31 one-line edits, plus `discover()` returning `Instrument`s and the rules switching to `inst.df`. Task 1's `tests/test_check.py` must still pass unchanged — the findings are the same.

- [ ] **Step 4: Run the full suite**

Run: `uv run --with pytest pytest -v`
Expected: PASS, including all of `tests/test_check.py`

- [ ] **Step 5: Commit**

```bash
git add src/rcol/instruments.py src/rcol/rtg.py src/rcol/_check.py tests/test_templates.py
git commit -m "feat!: instruments are Instrument objects, not DataFrames"
```

---

## Task 6: Errors and project state

**Files:**
- Create: `src/rcol/errors.py`, `src/rcol/_project.py`, `tests/conftest.py`
- Test: `tests/test_project.py`

**Interfaces:**
- Consumes: `normalise_all`, `CANONICAL_COLUMNS`, `SchemaError` from Task 3.
- Produces: in `errors.py` — `RcolError` (base), `SchemaError` (re-exported from `_schema`), `FormExistsError`, `DuplicateFieldError`, `MissingDependencyError`, `ProjectStatusError`, `VerificationError`. In `_project.py` — `connect(api_url: str | None = None, token: str | None = None) -> "redcap.Project"` — both default to `REDCAP_API_URL` / `REDCAP_API_TOKEN` from the environment (`python-dotenv` is already a dependency) and raise `RcolError` naming the missing variable rather than defaulting to any particular server, `read_dictionary(project) -> list[dict[str, str]]`, `record_id_field(records: Sequence[Mapping[str, str]]) -> str | None`, `assert_writable(project, *, allow_longitudinal: bool = False) -> None`, `backup_dictionary(project, backup_dir) -> Path`, `restore_dictionary(project, path) -> int`.

Every `RcolError` message states plainly whether anything was uploaded. `connect` reads the token from `RC_API_KEY` via `python-dotenv` when `token` is None.

`assert_writable` raises `ProjectStatusError` when `export_project_info()["in_production"]` is truthy (message points at the Online Designer, since Route B was rejected and production has no rcol path), when that key cannot be read at all (naming the `export_project_info` API right a metadata-only token may lack), and when `project.is_longitudinal` is true unless `allow_longitudinal`.

`assert_writable` reads longitudinal status from `export_project_info()["is_longitudinal"]`, never from `project.is_longitudinal`, which is memoised. `read_dictionary` calls `export_metadata()` — PyCap's default `format_type="json"` already returns a decoded `list[dict]` and short-circuits before pandas — and passes it through `normalise_all`. `record_id_field` returns `records[0]["field_name"]`, or `None` for an empty project; **the record-ID field is positional**, the first field of the first instrument, and PyCap hard-wires `_def_field = field_names[0]`. `backup_dictionary` writes `json.dumps(records, indent=2, ensure_ascii=False)` so the file round-trips exactly into `restore_dictionary`; `restore_dictionary` reads it back and imports it verbatim.

Tests use a `FakeProject` stub defined in a new `tests/conftest.py` so Task 8 can reuse it — a plain class with `export_metadata(format_type="json")` returning its records, `import_metadata(to_import, import_format)` recording to `last_import` (initially `None`), `export_project_info()`, and an `is_longitudinal` attribute. Its constructor takes `records: list[dict[str, str]]`, `in_production=0`, `is_longitudinal=False`, `project_info_raises=False`, `import_raises=None`, `mangle_on_import=False`. With `mangle_on_import`, a later `export_metadata` returns the imported records with every `field_name` passed through `check.mangle()` — this is how Task 8 tests the verification step against REDCap's measured silent rewrite without a server. No network, no mocking library.

- [ ] **Step 1: Write the failing tests**

```python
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

def test_record_id_field_from_record_zero_and_empty_project() -> None:
    assert record_id_field([{"field_name": "record_id", "form_name": "fal"}]) == "record_id"
    assert record_id_field([]) is None

def test_backup_then_restore_round_trips(tmp_path) -> None:
    p = FakeProject(records=SOME_RECORDS)
    path = backup_dictionary(p, tmp_path)
    assert json.loads(path.read_text(encoding="utf-8")) == SOME_RECORDS
    restore_dictionary(p, path)
    assert p.last_import == SOME_RECORDS
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run --with pytest pytest tests/test_project.py -v`
Expected: FAIL — `No module named 'rcol.errors'`

- [ ] **Step 3: Implement `src/rcol/errors.py` and `src/rcol/_project.py`**

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run --with pytest pytest tests/test_project.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/rcol/errors.py src/rcol/_project.py tests/conftest.py tests/test_project.py
git commit -m "feat: add project state reads and fail-closed guards"
```

---

## Task 7: The merge

**Files:**
- Create: `src/rcol/_merge.py`
- Test: `tests/test_merge.py`

**Interfaces:**
- Consumes: `Instrument` (Task 4), the error types (Task 6).
- Produces: `MergeResult` (frozen dataclass: `records: list[dict[str, str]]`, `forms_kept: list[str]`, `forms_added: list[str]`, `dropped_fields: list[str]`, `record_id_field: str`, `fields_before: int`, `fields_after: int`) — `record_id_field` is the `field_name` of `records[0]`, reported because REDCap takes the first field as the record ID (Q8, measured) and on an empty project the caller's argument order decides it and `merge(existing: Sequence[Mapping[str, str]], instruments: Sequence[Instrument], *, record_id: str | None, on_record_id: str = "drop") -> MergeResult`.

Pure — no network, no I/O. Existing rows are kept in their original order and position, new instruments appended in the order given. Refusals, all before anything is returned:

- An incoming `form_name` already present in `existing` → `FormExistsError` naming the form (no `replace` in this change).
- A field name appearing twice in the merged result → `DuplicateFieldError` listing every duplicate at once, grouped by name.
- An instrument's `requires` not satisfied by the merged result → `MissingDependencyError` naming the missing tokens and `rtg.study_participant_information`.

`record_id` handling: when `record_id` is not None and an incoming instrument carries that field name, drop that row and record it in `dropped_fields` (`on_record_id="drop"`), or raise `DuplicateFieldError` (`on_record_id="error"`). When `record_id` is None (empty project), the row is kept and the instrument becomes form 1.

- [ ] **Step 1: Write the failing tests**

```python
def test_existing_records_are_kept_verbatim_and_in_order() -> None:
    result = merge(EXISTING, [SOME_INSTRUMENT], record_id="record_id")
    assert result.records[:len(EXISTING)] == list(EXISTING)

def test_fal_record_id_record_is_dropped_and_reported() -> None:
    result = merge(EXISTING, [inst.fal], record_id="record_id")
    assert "record_id" in result.dropped_fields
    kept = [r for r in result.records if r["field_name"] == "record_id"]
    assert kept == [EXISTING[0]]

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

def test_existing_form_name_is_refused() -> None:
    with pytest.raises(FormExistsError, match="moca"):
        merge(EXISTING_WITH_MOCA, [rtg.moca], record_id="record_id")

def test_both_moca_variants_are_refused_listing_all_five() -> None:
    with pytest.raises(DuplicateFieldError) as e:
        merge([], [inst.moca, rtg.moca.rename_form("moca_b")], record_id=None)
    for name in ("moca_abstraction", "moca_digits", "moca_fluency",
                 "moca_letter_a", "moca_repetition"):
        assert name in str(e.value)

def test_missing_dob_dependency_is_refused_naming_the_provider() -> None:
    with pytest.raises(MissingDependencyError) as e:
        merge([], [rtg.moca], record_id=None)
    assert "dob" in str(e.value)
    assert "study_participant_information" in str(e.value)

def test_dependency_satisfied_when_provider_is_uploaded_together() -> None:
    merge([], [rtg.study_participant_information, rtg.moca], record_id=None)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run --with pytest pytest tests/test_merge.py -v`
Expected: FAIL — `No module named 'rcol._merge'`

- [ ] **Step 3: Implement `src/rcol/_merge.py`**

Check in this order: form collision, then record_id resolution, then duplicate field names over the resolved result, then dependencies. Each check reports *all* its violations, not the first.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run --with pytest pytest tests/test_merge.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/rcol/_merge.py tests/test_merge.py
git commit -m "feat: add additive dictionary merge"
```

---

## Task 8: add_instruments

**Files:**
- Create: `src/rcol/upload.py`
- Modify: `src/rcol/__init__.py`
- Test: `tests/test_upload.py`

**Interfaces:**
- Consumes: everything from Tasks 3, 4, 6, 7, including the `FakeProject` fixture in `tests/conftest.py`.
- Produces: `UploadResult` (frozen dataclass: the `MergeResult` fields plus `project_backup: Optional[Path]`, `uploaded: bool`, and `__str__`) and `add_instruments(project, instruments: Union[Instrument, Sequence[Instrument]], *, plan_only: bool = False, backup: bool = True, backup_dir: Union[str, Path] = ".", on_record_id: str = "drop", allow_longitudinal: bool = False) -> UploadResult`. Both re-exported from `rcol`.

Sequence: `assert_writable` → `check()` on the instruments, raising on any `error`-severity finding → `read_dictionary` → `record_id_field` → `merge` → if `plan_only`, return → `backup_dictionary` (a failed write aborts, nothing is uploaded) → `import_metadata(result.records, import_format="json")`. After a successful import, **verify** (below). Do not reuse the `Project` object afterwards — its caches are stale; build a fresh `Project` for the re-export.

**The verification step, specified.** Comparing `field_name` alone is not enough: of the two silent corruptions actually measured, only one changes a field name. A `choices` key left unrenamed loses every option while every `field_name` stays identical, and a key-order mistake moves values between columns without touching any name. So the diff is over whole records.

```python
def verify_import(sent: Sequence[Mapping[str, str]],
                  returned: Sequence[Mapping[str, str]]) -> list[Discrepancy]:
    """Every way REDCap's stored dictionary differs from what was sent."""
```

`Discrepancy` is a frozen dataclass: `field_name: str`, `column: str`, `sent: str`, `returned: str`. One per differing cell, plus `column="<missing>"` for a sent field absent from the re-export and `column="<added>"` for the reverse. Both sides pass through `normalise_all` first, so the comparison is key-for-key in canonical order and never trips on a key the server omitted.

`UploadResult` carries `discrepancies: list[Discrepancy]`. A non-empty list means REDCap stored something other than what rcol sent — `add_instruments` raises `VerificationError` listing them, because by that point the dictionary is already written and the researcher needs to know before they collect data against it. `backup_dictionary`'s path is named in the message.

On `requests.RequestException` from the import — note `RedcapError` *is* `RequestException`, so a read timeout arrives here and the import may have applied — re-export the dictionary and raise `RcolError` reporting which forms are *actually* in the project now. Never say "nothing was uploaded" on this path.

- [ ] **Step 1: Write the failing tests**

```python
def test_plan_only_sends_nothing() -> None:
    p = FakeProject(records=EXISTING)
    result = add_instruments(p, inst.tmt, plan_only=True)
    assert result.uploaded is False
    assert p.last_import is None

def test_upload_preserves_existing_forms() -> None:
    p = FakeProject(records=EXISTING)  # has "demographics"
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

def test_silent_mangling_is_caught_and_raises(tmp_path) -> None:
    """REDCap rewrites bad names without erroring — the re-export must catch it."""
    p = FakeProject(records=EXISTING, mangle_on_import=True)
    with pytest.raises(VerificationError, match="bdi_ii_16"):
        add_instruments(p, inst.bdi_ii, backup_dir=tmp_path)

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
    with pytest.raises(RcolError):
        add_instruments(p, inst.tmt, backup_dir=tmp_path / "does" / "not" / "exist")
    assert p.last_import is None

def test_timeout_reports_actual_project_state_not_nothing_uploaded() -> None:
    p = FakeProject(records=EXISTING, import_raises=ReadTimeout())
    with pytest.raises(RcolError) as e:
        add_instruments(p, inst.tmt, backup=False)
    assert "nothing was uploaded" not in str(e.value).lower()

def test_refusal_happens_before_any_write() -> None:
    p = FakeProject(records=EXISTING)
    with pytest.raises(MissingDependencyError):
        add_instruments(p, rtg.moca, backup=False)
    assert p.last_import is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run --with pytest pytest tests/test_upload.py -v`
Expected: FAIL — `No module named 'rcol.upload'`

- [ ] **Step 3: Implement `src/rcol/upload.py` and extend `src/rcol/__init__.py`**

`UploadResult.__str__` renders the summary a researcher reads: forms kept, forms added, field count before and after, dropped fields, backup path.

- [ ] **Step 4: Run the full suite**

Run: `uv run --with pytest pytest -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/rcol/upload.py src/rcol/__init__.py tests/test_upload.py
git commit -m "feat: add additive add_instruments upload"
```

---

## Task 9: Documentation, tutorials, release 1.0.0

**Files:**
- Create: `tests/test_docs.py`
- Modify: `README.md` (2 call sites), `docs/index.md`, `docs/setup/index.md`, `docs/setup/upload-instruments.md` (2 call sites + the broken backup snippet at :248 + the warning at :234-237), `docs/setup/survey-mode.md`, `docs/instruments/general.md` (markdown-exec tables now need `.df`), `tutorial_custom_instruments.py`, `tutorial_existing_instruments.py`, `tutorial_existing_instruments_rtg.py`, `pyproject.toml`, `CHANGELOG.md`

**Interfaces:**
- Consumes: the public API from Task 8.
- Produces: no code interface.

Every `pd.concat(...)` + `import_metadata(...)` pair becomes `rcol.add_instruments(project, [...])`. The backup snippet at `upload-instruments.md:248` is replaced by `rcol.backup_dictionary`. The "Handling Existing Instruments" warning moves *above* the copy-paste scripts and says what actually happens. `tutorial_existing_instruments.py`'s `dir(rtg)` reflection over all 25 instruments is removed — it cannot work now that the moca collision and the `[dob]` dependencies are enforced, and it was the most destructive example shipped.

Add a CHANGELOG entry for 1.0.0 that leads with the break: `from rcol.instruments import fal` now gives an `Instrument`, `pd.concat([fal, ehi])` raises, use `rcol.add_instruments`.

- [ ] **Step 1: Write the failing test**

Create `tests/test_docs.py`:

```python
REPO = Path(__file__).resolve().parent.parent
# docs/superpowers holds the plan and the design, which must KEEP the word
# `import_metadata` — they describe the call. Only user-facing docs are watched.
WATCHED = sorted(
    [REPO / "README.md"]
    + [p for p in (REPO / "docs").rglob("*.md") if "superpowers" not in p.parts]
    + list(REPO.glob("tutorial_*.py"))
)

def test_watched_files_were_found() -> None:
    assert len(WATCHED) >= 12

@pytest.mark.parametrize("path", WATCHED, ids=lambda p: p.name)
def test_no_direct_import_metadata_call(path: Path) -> None:
    """The destructive recipe must not survive in docs or tutorials."""
    assert "import_metadata" not in path.read_text(encoding="utf-8")
```

The `test_watched_files_were_found` canary stops the glob silently matching nothing.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run --with pytest pytest tests/test_docs.py -v`
Expected: FAIL, listing the nine call sites

- [ ] **Step 3: Rewrite the docs and tutorials, bump to 1.0.0**

- [ ] **Step 4: Run the full suite and build the docs**

Run: `uv run --with pytest pytest -v`
Expected: PASS
Run: `uv run --with mkdocs mkdocs build --strict`
Expected: builds clean (catches `.df` misses in the markdown-exec tables)

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "docs: migrate to add_instruments; release 1.0.0"
```
