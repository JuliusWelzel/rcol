# Known minor issues — carried over from the 1.0.0 additive-upload work

Each was raised by a task reviewer, consciously deferred, and re-triaged by the
whole-branch review on 2026-12-05, which judged all of these safe to keep deferred.
Three others were pulled forward and fixed before merge.

Not a backlog commitment — a record so nobody has to rediscover them.

- **Task 1** — `choice_label_pipe` misses a pipe in a label when the fragment also contains a comma (`1, a|b, c | 2, d`) — any parse of this is ambiguous; docstring should state the limit.
- **Task 1** — `check.py:105` fallback detail says "(see name_rejected)" for names like `_abc` where no rejection rule fires — misleading wording.
- **Task 1** — `mangled_collision` uses `setdefault(name, key)`, so a name colliding across >2 instruments reports only the first.
- **Task 1** — `instruments.py:903` hard-coded in `check.py:41-45` will go stale; brief-mandated, no test ties it to the real line.
- **Task 1** — `check.py:79,84` — `Mapping` unparameterised, `_rows` missing a return type.
- **Task 1** — `discover()` has no underscore filter; the 31-count test guards it today.
- **Task 2** — `uv.lock` remains ignored; if the maintainer wants reproducible CI installs, tracking it is a separate change.
- **Task 2** — `__init__.py:4` docstring still says `check.discover()`; should be `_check.discover()`.
- **Task 2** — `test_report_check_findings`'s `assert True` is a no-op — plan-mandated and acceptable, but deserves a comment saying it is deliberately non-failing.
- **Task 2** — `CHANGELOG.md` has no `[0.0.8]` entry; the gap predates this branch.
- **Task 2** — `test_rcol_exports_check` checks only `rcol.check`, not `Finding` / `format_findings` / `mangle`.
- **Task 2A** — no direct unit test for `_slug`; `ß` and capital umlauts are in the table but unexercised. A parametrized test pinning `"Größe"`→`"groesse"`, `"Über"`→`"ueber"`, `"a -b"`→`"a_b"` would catch a regression in those branches.
- **Task 2A** — `test_charset_detail_names_what_redcap_would_rewrite_it_to` now duplicates the test above it and its name no longer matches what it asserts — plan-mandated, worth deleting or renaming in cleanup.
- **Task 2A** — `_slug` does not handle capital `ẞ` (U+1E9E) or NFD-decomposed umlauts; `unicodedata.normalize("NFC", ...)` would close it. Hypothetical for current labels.
- **Task 2A** — CHANGELOG puts the Python floor under `### Changed` though it is breaking — cosmetic.
- **Task 2B** — `tests/test_hook.py:650` declares `capsys` unused.
- **Task 2B** — the config test does not assert `pass_filenames is False` or the `entry` value, and nothing exercises the `_check is None` import-failure branch.
- **Task 2B** — `tests/test_hook.py:645` mutates `sys.path` at import with no cleanup.
- **Task 2B** — the hook's failure print shows only `repr(exc)`, hiding the traceback.
- **Task 3** — `np.float32` is not a `float` subclass — unreachable via `df.to_dict`, which boxes to native types.
- **Task 3** — the magic `31` in the package-wide test is brittle; plan-mandated.
- **Task 3** — the `except TypeError` guarding the NaN comparison is broader than `pd.NA` — any object whose `!=` raises TypeError is blanked to `""` rather than stringified. No such wire value exists in practice.
- **Task 4** — `inst.fields[0]["field_name"] = ...` still mutates state — direct misuse of a near-private attribute; `MappingProxyType` would close it.
- **Task 4** — `requires="abc"` silently becomes `("a","b","c")`.
- **Task 4** — redundant `str()` in `field_names()`; `[operator]` code in the `_repr_html_` ignore may be unnecessary.
- **Task 4** — `test_df_is_a_dataframe_with_the_18_columns` is near-tautological, since `df` passes `columns=` itself.
- **Task 5** — isort ordering of the `Instrument` import in test_templates.py.
- **Task 5** — `_check.py:216` runs ~99 chars, longer than its neighbours.
- **Task 5** — `name` and `form_name` repeated verbatim in every rtg.py call (~200-char lines); brief-mandated, and a later `Instrument.from_data(name, data)` could derive them.
- **Task 6** — `load_dotenv` runs even when both values are supplied; no test for backup-dir creation or filename pattern.
- **Task 7** — the purity test mutates `result.records[0]` (an existing row) rather than `records[-1]` (an instrument row), so it would not have caught an aliasing leak. Property verified sound by the controller; the test is still weaker than it looks.
- **Task 7** — `"moca" in msg` is satisfied by the hint text; assert `"'moca'"` instead.
- **Task 7** — only collision-before-duplicates is pinned; nothing pins record_id-before-duplicates or duplicates-before-dependencies.
- **Task 7** — `on_record_id="error"` aggregation tested with a single instrument only.
- **Task 7** — `dropped_fields` can repeat a name when two instruments both carry `record_id`.
- **Task 7** — the no-op normalise fixture is itself built through `normalise`, so it tests idempotence rather than a recorded real export.
- **Task 8** — `UploadResult.discrepancies` is always `[]` on success (non-empty raises first) — keep the field, document the contract.
- **Task 8** — `verify_import` ignores record order and collapses duplicate `field_name`s; duplicates are refused upstream by `merge`.
- **Task 8** — a test name says "before any read" but asserts only `last_import is None`; the `result` signature exceeds 88 columns.
- **Task 9** — the prompt test's `checked >= 3` is not tied to the three named files; its per-line detection could misread a multi-line `add_instruments(` call with `plan_only=True` on a later line. Both narrow; the parametrized canary covers the case that matters.
