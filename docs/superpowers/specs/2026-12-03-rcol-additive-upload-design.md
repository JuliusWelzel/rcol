# rcol: additive instrument upload

Design document — 2026-12-03

## Intent

Today, uploading instruments with rcol destroys a REDCap project. A researcher who
already has instruments in a project and runs the documented one-liner loses every
instrument not named in their script, along with its data. This was reported during
office hours on 2026-12-02.

The cause is not in rcol. `src/rcol/` contains zero functions and zero classes — it is
17,026 lines of pandas DataFrames and nothing else. The destruction happens in REDCap:
the **Import Metadata** API call replaces the *entire* data dictionary, and any form
absent from the payload is deleted. REDCap exposes no additive metadata endpoint; the
only additive paths (Online Designer instrument ZIP, Shared Library) are UI-only.

So the fix is a read-merge-write cycle, and it has to live in rcol, because nothing
else will do it.

### Why now

The behaviour is actively costing users data, and the docs make it worse rather than
better. There are nine `import_metadata` call sites across the README, the docs and the
three tutorial scripts, every one of them destructive. The only warning
(`docs/setup/upload-instruments.md:234-237`) sits *below* the copy-paste scripts on that
page, and says "overwrites existing metadata" — which a researcher reads as "my fields
get updated", not "my other six instruments disappear". The single safety net offered,
the backup snippet at `docs/setup/upload-instruments.md:248`, is broken: it calls
`to_csv(index=False)` on a frame whose index *is* `field_name`, so the backup silently
contains no field names and cannot restore.

### What success looks like

A researcher adds an instrument to a project that already has instruments, and nothing
else in that project moves. When rcol cannot do that safely, it refuses before any
network write and says why in language the user understands.

## Goals

1. Adding instruments to a project with existing instruments leaves those instruments
   bit-for-bit intact, including field order inside them.
2. The silent column-shift corruption (below) is structurally impossible, not documented.
3. Pre-flight failures — duplicate field names, form collisions, unmet cross-instrument
   references, wrong project status — are caught before any write, with messages a
   non-programmer can act on.
4. Every upload is recoverable from a backup rcol wrote and named.

## Non-goals

- **Field-level editing.** No API for "insert a question after field X" or
  "rewrite this branching logic". Out of scope.
- **Creating projects.** rcol works against a project that already exists.
- **Record data.** Metadata/data dictionary only. rcol never touches records.
- **Event mappings and survey configuration.** rcol cannot create them and will not
  pretend to; see Constraints.
- **Renaming existing fields in a live project.** That is a UI operation with data
  consequences no API call can take responsibility for.

## Anti-goals

Things that would make this a failure even if it worked:

- **Adding an instrument becomes harder than editing a dict literal.** The maintainer's
  commit history is single-file data edits; 17 of 66 commits touch the two data modules
  and are content fixes. Any design that makes instrument #32 a multi-file ceremony,
  or that requires regenerating and re-blessing golden files on every German label fix,
  will rot.
- **A validator that rejects rcol's own data.** See Constraints.
- **Silent test loss.** `tests/test_templates.py` discovers instruments by
  `isinstance(value, pd.DataFrame)` over module globals. Anything that is not a bare
  module-level DataFrame is skipped with no failure and no warning. A change that
  quietly drops 31 instruments out of CI is worse than no change.
- **A safe path added *beside* the dangerous one.** The destructive recipe is not only in
  the docs — `docs/setup/upload-instruments.md:120` tells readers to save it as
  `upload_instruments.py`, so every researcher who completed onboarding has that file on
  disk. Fixing the docs does not reach them.

## Constraints

### REDCap and PyCap (all verified)

- **Import Metadata replaces the whole dictionary.** Confirmed against REDCapR,
  redcapAPI and multiple institutional KBs. It is documented as available only for
  projects in **Development** status.
- **REDCap parses the dictionary CSV by column POSITION and discards the header row.**
  Decisive evidence: PyCap issue #190, where a one-column left shift with correctly
  spelled headers produced errors naming *field labels* as invalid field types — which
  name-based mapping cannot produce. rcol's column 6 is named `choices`; REDCap's API
  name is `select_choices_or_calculations`. rcol works today **only** because `choices`
  sits in slot 6.
  - Consequence: `pd.concat([exported, rcol_frame])` yields **19 columns** (both
    spellings, each half empty), shifting 13 columns right and importing garbage **with
    no error**. This is the highest-risk failure mode in the whole change.
- `export_metadata(format_type="df")` returns `field_name` as the DataFrame **index**
  (PyCap sets `index_col="field_name"`), with 17 ordinary columns.
- `read_csv` type inference corrupts validation bounds on round-trip: `0` / `120` come
  back as `"0.0"` / `"120.0"`.
- **PyCap memoises project state for the object's lifetime.** `base.py` sets
  `_metadata`, `_forms`, `_field_names`, `_def_field`, `_is_longitudinal` to `None` and
  each property caches on first access. `def_field` is `field_names[0]`. `forms` is
  `list(set(...))` — **unordered**, and nondeterministic across runs.
- `export_project_info()` reports status under the key **`in_production`** (verified in
  `redcap/methods/project_info.py:35`), not `project_status`.
- `RedcapError` **is** `requests.RequestException`. A `ReadTimeout` after the POST
  reached the server arrives at the same `except` as a REDCap rejection, and the import
  may have applied.
- REDCap auto-snapshots the dictionary before any upload, so damage is recoverable by
  the project owner through the UI — but users do not know this.

### rcol's own data (all verified by running it)

- ~~**22 field names exceed REDCap's 26-character variable-name limit**~~
  **SUPERSEDED 2026-12-05 — there is no 26-character limit.** Measured: the real
  limit is 100, and rcol's longest name is 46. All 22 are fine. The counts were
  right; the attribution to a REDCap rule was not. See "Settled by measurement".
- **9 `bdi_ii` field names are non-ASCII** (`bdi_ii_16_schlafstörungen`); one also
  contains a hyphen (`bdi_ii_9_suizidgedanken_oder_-wünsche`).
- **17 of 25 rtg instruments reference `[dob]`**, which lives only in
  `rtg.study_participant_information`. `rtg.fal_initial_questionnaire` also needs
  `[sex]`; `rtg.jebsen_taylor_hand_function_test` also needs `[study_indication]`.
  Uploading `rtg.moca` alone imports cleanly, raises nothing, and leaves `moca_age` — a
  `calc` over `[dob]` driving MoCA's age adjustment — permanently blank.
- **`instruments.moca` and `rtg.moca` share 5 field names**, so "upload everything"
  is rejected by REDCap for duplicate field names.
- `instruments.ehi` has `form_name` `edinburgh_handedness` — the only instrument whose
  variable name differs from its form name.
- `instruments.fal` is the only instrument shipping a `record_id` row, and it is its
  first field. In every project built by the shipped docs, `fal` is therefore form 1 and
  its `record_id` is REDCap's record ID field.
- Every instrument has exactly **one** `form_name`, repeated identically on every row.
- 16 cells contain embedded newlines, including a multi-line `calc` in column 6 of
  `rtg.aachener_aphasia_test`.

### Packaging

~~`requires-python = ">=3.8"`; CI runs pytest on 3.8–3.13~~ **SUPERSEDED — the floor is
`>=3.10`** (PEP 604 needs it at runtime) and CI runs 3.10–3.14 across Windows, Linux and macOS.
`PyCap>=2.0.0` and `pandas>=1.5.0` are already hard runtime dependencies. There is no
conftest, no fixtures and no mocking anywhere in the test suite.

## Approaches considered

Four designs were developed independently and scored by three judges each (safety for
non-programmer users, maintenance burden for a solo academic maintainer, migration and
backward compatibility), followed by a cross-cutting completeness critique. Scores:
plain functions 7.3, plan/apply object 7.0, wrapper class 6.3, full typed schema 6.0.

Three routes were then put to the maintainer:

**A — API merge.** rcol reads the dictionary, merges in memory, writes it all back in
one call. Fully scripted. Trades off: Development status only; it is the only route that
rewrites fields the user never asked to touch, so it introduces an encoding/corruption
risk the destructive one-liner does not have; and replacing a form destroys its survey
settings and event mappings, which live outside the data dictionary.

**B — File handoff.** rcol writes a single-instrument CSV; the user uploads it in the
Online Designer. Cannot delete anything, works in Production via Draft Mode, works on
longitudinal projects, preserves event mappings and survey config, needs no API export
rights. Trades off: a manual click, and the end of the fully-scripted story.

**C — Both, file by default, API for empty Development projects.**

**Chosen: A**, by the maintainer. Their reason: a REDCap database should only ever be
created from Python code, so a route that depends on a human clicking in the Online
Designer defeats the purpose of the package. They also noted that the "readable diffs
for clinical co-authors" argument for CSV package data does not hold, because clinicians
will never read it.

The maintainer separately stated they are happy to change how instruments are structured
in the package.

## Decided

### Theirs

1. rcol owns the upload. It becomes a small client library, not only templates.
2. Route A: API merge, pure Python, no Online Designer handoff.
3. The instrument structure may change.
4. **Break the old API loudly.** The module-level names become `Instrument` objects, so
   `pd.concat([fal, ehi, bdi_ii])` raises on upgrade instead of silently producing a
   destructive payload. This is the only mechanism that reaches the researchers who
   already have `upload_instruments.py` saved on disk, and it is chosen deliberately for
   that reason. Consequences, accepted: a major version bump, and rewriting the nine
   documented call sites, the three tutorial scripts, `tests/test_templates.py` and the
   CI smoke step.
5. **A field-name rename migration is a separate change.** It gets its own decision
   and its own release, because it breaks field names in projects already collecting
   data.

   **UPDATED 2026-12-05.** This decision was conditioned on a scratch import showing
   whether REDCap *rejects* the over-length or non-ASCII names. It has been run, and
   the answer is neither of the options this decision contemplated. Over-length is a
   non-issue (limit 100, longest 46). Non-ASCII is **not rejected — it is silently
   rewritten**: the nine `instruments.bdi_ii` names land in REDCap stripped of their
   umlauts (`bdi_ii_16_schlafstörungen` → `bdi_ii_16_schlafstrungen`), with no error.
   The migration is therefore no longer contingent: it is triggered, for the nine
   non-ASCII names only. What remains open is whether it ships *before* the upload
   (see "Open decision" below).
6. **Licensing does not gate this release.** It is handled on its own track; the design
   is sized against the current 31-instrument inventory.

### Mine (stated as my call, with reasons)

4. **An offline check ships first, alone, before any upload code.** `rcol.check()` plus
   a pytest over all 31 instruments, reporting — not failing on — REDCap's documented
   rules: character set, cross-instrument duplicate field names,
   unresolved `[token]` references, and `^-?\d+\.0$` validation bounds. It needs no
   server and no new dependency. Reason: it surfaces every defect listed under
   Constraints in one run, and it answers Open question 1, which can invalidate part of
   the upload design. Building the upload first risks aiming it at the wrong problem.
   Report, never refuse: a build that breaks on a German label fix will be disabled.

5. **A thin `Instrument` class, with authoring unchanged.** Instruments keep their
   hand-written list-of-dicts exactly as they are; `Instrument` wraps one. Reason: the
   decisive objection to a class was that it makes authoring worse — that objection is
   answered by not touching the literals. What the class buys that a DataFrame
   structurally cannot:
   - **Declared dependencies.** `requires=["dob"]` has no home in REDCap's 18 columns,
     and the unmet-`[dob]` case is the only defect found that produces a *silently
     wrong clinical value* rather than a loud failure.
   - **`form_name` as an instrument-level property**, instead of a string repeated
     identically on all 860 rows.
   - **Identity for error messages** — `instruments.moca` vs `rtg.moca` instead of two
     indistinguishable frames.
   - **`rename_form()`**, for deploying an instrument under a second form name
     (e.g. `moca_t2`). This does **not** resolve the `instruments.moca` / `rtg.moca`
     collision: REDCap field names are project-global, so the 5 shared field names
     still collide after a form rename. Uploading both MoCA variants into one project
     is unsupported, and `check()` reports the collision. Field-level renaming stays a
     non-goal.

   `Instrument.form_name` is authoritative and overwrites whatever the dicts carry, so
   deleting `form_name` from the literals is optional later cleanup, not part of this
   change. `Instrument.df` returns a DataFrame, so `markdown-exec` docs rendering and
   user code that slices columns keep working once they reach through `.df` — see
   Theirs 4 for the deliberate break.

6. **pandas never touches the wire.** ~~CSV in both directions.~~
   **REVISED 2026-12-05 — the wire is JSON, not CSV.** `export_metadata()` (PyCap's
   default `format_type="json"` returns a decoded `list[dict]` and short-circuits
   before pandas) → merge as dicts keyed by `field_name` → `import_metadata(records,
   import_format="json")`. The reason for excluding pandas is unchanged and still
   holds: it deletes the 19-column class, both directions of dtype inference, the
   `index.name` landmine and the pandas-version exposure. JSON replaces CSV because
   it removes the quoting, escaping and `""`-versus-NaN layers around German labels
   and multi-line `calc` strings as well.

   **This does not relax the ordering rule.** The 2026-12-05 measurement showed REDCap
   reads the JSON payload *positionally*. All 18 keys, canonical names, canonical
   order, on every record — the same contract the CSV design had, carried over intact.

7. **Merge only; nothing is ever deleted in this change.** `replace=[...]` is
   deliberately deferred to a later change. Reason: the goals here are entirely
   additive; deferring it removes the survey-settings and event-mapping destruction
   described under Route A, which rcol cannot see or restore; and it makes the first
   cut substantially smaller. An incoming instrument whose form already exists in the
   project is refused, naming the form.

8. **Not a dry run by default.** `plan_only=True` is one keyword away and is what the
   docs show for the first walkthrough. Reason: a default that does nothing teaches
   people to append a flag without reading it. The safety is in the semantics — nothing
   is deleted — not in a confirmation step.

9. **No interactive prompt.** These scripts run in a VS Code terminal and in notebooks,
   where `input()` either hangs or is answered reflexively.

10. **Backup is the raw export bytes**, written before any change and named in the
    result. Paired with `restore_dictionary()`. Reason: a re-serialised frame is how the
    current docs snippet became unusable.

11. **Fail closed on project state.** Refuse when `in_production` is 1. REDCap
    documents Import Metadata as Development-only, and Route B — the only
    production-capable route — was rejected, so **production projects have no rcol
    upload path**. That is a consequence of choosing Route A and belongs in the docs and
    in the error message, which points the user at the Online Designer. Refuse too when
    the status cannot be read at all, naming the missing API right (`export_project_info`
    needs its own right, which a metadata-only token may lack) rather than guessing.
    Refuse when `is_longitudinal` is true unless the caller passes an explicit flag,
    because rcol cannot create event mappings and an unmapped instrument is invisible in
    the UI — the user concludes the upload failed.

12. **Never read project state from PyCap's memoised properties.** Take the record ID
    field from row 0 of the freshly exported dictionary, not `project.def_field`; derive
    form names from that export, not `project.forms`.

13. **On a failed import, re-export and report what is actually in the project.** Do not
    print "nothing was uploaded" — on a read timeout that is false, and it is the case
    where the truth matters most.

14. **Dependency check runs inside the upload.** When an incoming instrument references
    `[dob]`/`[sex]`/`[study_indication]` and the merged dictionary does not contain them,
    name them and point at `rtg.study_participant_information`.

15. **`fal`'s `record_id` row is dropped when the project already has a record ID
    field**, and the drop is reported in the result. Reason: REDCap permits exactly one
    record ID field; the project already has it; dropping is the only resolution that
    lets the flagship case — adding `fal` to an existing project — work at all.
    Refusing would leave a non-programmer stuck with no obvious action. `on_record_id=
    "error"` is available for anyone who disagrees. Into a genuinely empty project the
    row is kept and `fal` becomes form 1, field 1, exactly as today.

16. **The backup is written before any change to a `backup_dir` that defaults to the
    working directory, and a failed backup aborts the upload.** Reason: goal 4 says
    every upload is recoverable from a backup rcol wrote and named; a backup that
    silently did not land makes that false. `backup=False` opts out explicitly.
    REDCap's own auto-snapshot is a safety net the user has never heard of, not a
    substitute.

## Left to the builder

- Module layout and file names, beyond `rcol.check()` and the upload entry point being
  importable from the `rcol` top level (`src/rcol/__init__.py` is currently 0 bytes).
- Exception hierarchy and exact message wording, subject to: state plainly whether
  anything was uploaded, and name the line of code that resolves the problem.
- How `tests/test_templates.py` discovers `Instrument` objects. It must not silently
  skip them — add a canary asserting the expected instrument count.
- The stub-project test double. There is no mocking library in the dev dependencies;
  adding one is the builder's call.
- Whether `Instrument` is constructed eagerly at import or lazily.
- Migration wording for the nine documented call sites and the three tutorial scripts.

## Outstanding, not blocking

Neither of these blocks this design. Both are recorded so they are not lost.

1. ~~**Does REDCap accept the over-length and non-ASCII field names?**~~
   **ANSWERED 2026-12-05 by measurement.** Over-length: a non-issue, the limit is 100.
   Non-ASCII: accepted and **silently rewritten**, which is worse than the rejection
   this question anticipated. A rejection would have made the failure visible; instead
   the quick start appears to work while the project's field names quietly differ from
   the package's. See "Settled by measurement" for the full table.

2. **Licensing.** There is no LICENSE file and no `license` field in `pyproject.toml`;
   `README.md:176` says MIT. The package ships full item text for BDI-II, MoCA, SF-12,
   Jebsen-Taylor and the Stroke Impact Scale, and
   `rtg.jebsen_taylor_hand_function_test` carries a REDCap Shared Library `tinyId`
   annotation. Handled on its own track (Theirs 6).

---

## Settled by measurement, 2026-12-05

Everything in this section was measured against redcapdev.uol.de (REDCap,
Development project, empty). It replaces the inferences the rest of this
document marks as unverified. Raw report:
`docs/superpowers/specs/2026-12-05-redcap-probe-results.json`.

### The wire is POSITIONAL, even for JSON

Sending the 18 keys with `field_label` and `field_note` swapped put each
value in the *other* field. `format=json` is read by key order, not by key
name. The intuitive assumption was wrong.

Consequences, all now mandatory rather than precautionary:

- Every record emits all 18 keys, in REDCap's exact order, always.
- `choices` must be renamed to `select_choices_or_calculations`. Measured:
  a radio field sent with the options under `choices` imported **without an
  error** and came back with `select_choices_or_calculations` empty. The
  options were silently discarded.
- Omitting keys is not possible. A 4-key record was rejected with
  *"invalid field types … Omitted (D3)"* — REDCap read the 4th key's value
  (`field_label`) as the field type. The error message is itself proof of
  positional parsing.
- An unknown key appended after the 18 is ignored. One inserted among them
  would shift every later value. Never add a key.

### REDCap SILENTLY REWRITES bad field names

It does not reject them. Measured rewrites:

| sent | became |
|---|---|
| `sexualitaet_ue_über` | `sexualitaet_ue_ber` (non-ASCII **stripped**, not transliterated) |
| `bad name` | `bad_name` |
| `BadName` | `badname` |
| `bad-name` | `badname` |
| `a__b` | `a_b` |

This makes rcol's validator a **necessity, not a convenience**: it is the
only thing standing between a researcher and a project whose field names
are not the ones their code refers to.

**rcol has this bug today.** Nine `instruments.bdi_ii` names, generated at
`src/rcol/instruments.py:903` from German label text, are rewritten on
every upload: `bdi_ii_16_schlafstörungen` becomes
`bdi_ii_16_schlafstrungen`, and so on for all nine. No two collide after
rewriting, so no data is cross-contaminated, but every one of them is
unreachable by the name the package uses.

### REDCap DOES hard-reject these

Each produced an error and imported nothing:

- a leading digit — `1field`
- a trailing underscore — `trailing_`
- `<form>_complete`
- over **100** characters

### The 26-character limit does not exist

Measured: 26, 27, 30, 40, 64 and 100 characters all accepted verbatim; 101
rejected with *"cannot be more than 100 characters in length"*. **The real
limit is 100.** All 22 of rcol's names over 26 characters are fine — the
longest in the package is 46. This rule is dropped, not demoted.

### Reserved words are NOT rejected on this server

`new`, `class`, `submit` and `redcap_test` were all accepted verbatim. The
REDCap FAQ's reserved-word list does not reflect this version's behaviour.
Keep a warning for `redcap_`-prefixed names, since they are indistinguishable
from REDCap's own export columns, but it must not block an upload.

### Confirmed as assumed

- **Absent forms are deleted.** Two forms imported, then one; the other was
  gone. The premise of this whole redesign, now measured rather than inferred.
- **The record-ID field is positional.** A dictionary whose first field was
  `subject` made `subject` the record ID; PyCap's `def_field` agreed.


---

## Open decision, 2026-12-05

The measurement left exactly one question that is not mine to settle.

`check()` now classes a non-ASCII field name as `error`, because REDCap rewrites it
silently and nothing else would catch it. `add_instruments()` raises on any `error`.
Together those mean **`instruments.bdi_ii` cannot be uploaded** until its nine
generated names are fixed — and `rtg.bdi_ii`, if it shares the generator.

Three ways to resolve it, and the choice belongs to the maintainer:

1. **Fix the generator first** (`src/rcol/instruments.py:903`), transliterating
   `ü→ue`, `ö→oe`, `ä→ae`, `ß→ss` and dropping the stray hyphen, then ship the upload.
   The rename migration (Theirs 5) comes forward into this release. It changes field
   names in any project that already collected BDI-II data under the rewritten names —
   but those projects hold `bdi_ii_16_schlafstrungen` today, not the package's name,
   so they are already inconsistent with the package.
2. **Ship the upload with `bdi_ii` unusable**, and migrate separately. Honest and
   loud, but it withdraws a shipped instrument.
3. **Demote the charset rule to `warning`** and let REDCap keep rewriting. Preserves
   today's behaviour, including today's bug. Not recommended: it makes `check()`
   report a defect it then allows through.

Option 1 is the smallest honest change and the one I would take, but it widens this
release's scope, which was explicitly decided against in Theirs 5.
