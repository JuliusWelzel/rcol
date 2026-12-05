"""The public upload: add instruments to a REDCap project without replacing it.

``add_instruments`` orchestrates; every check lives in the module that owns it.
Sequence: assert_writable -> check -> read -> merge -> (plan_only: stop) ->
backup -> import -> verify. Every failure before the import says nothing was
uploaded; a failure at or after it never does, because it may have applied.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from rcol._check import Finding, check, format_findings
from rcol._merge import merge
from rcol._project import (
    assert_writable,
    backup_dictionary,
    read_dictionary,
    record_id_field,
)
from rcol._schema import normalise_all
from rcol.errors import RcolError, VerificationError
from rcol.instrument import Instrument

_MISSING = "<missing>"
_ADDED = "<added>"


@dataclass(frozen=True)
class Discrepancy:
    """One cell where REDCap's stored dictionary differs from what was sent."""

    field_name: str
    column: str
    sent: str
    returned: str


def verify_import(
    sent: Sequence[Mapping[str, str]],
    returned: Sequence[Mapping[str, str]],
) -> list[Discrepancy]:
    """Every way REDCap's stored dictionary differs from what was sent.

    Whole-record diff, keyed by ``field_name``: a lost ``choices`` option list or
    a value moved between columns changes no field name but does change a cell.
    """
    sent_n = normalise_all(sent)
    returned_n = normalise_all(returned)
    returned_by_name = {r["field_name"]: r for r in returned_n}
    sent_names = {r["field_name"] for r in sent_n}

    found: list[Discrepancy] = []
    for rec in sent_n:
        name = rec["field_name"]
        other = returned_by_name.get(name)
        if other is None:
            found.append(Discrepancy(name, _MISSING, name, ""))
            continue
        for column, value in rec.items():
            if value != other[column]:
                found.append(Discrepancy(name, column, value, other[column]))
    for rec in returned_n:
        if rec["field_name"] not in sent_names:
            found.append(Discrepancy(rec["field_name"], _ADDED, "", rec["field_name"]))
    return found


@dataclass(frozen=True)
class UploadResult:
    """What an upload did (or, with ``plan_only``, would do)."""

    records: list[dict[str, str]]
    forms_kept: list[str]
    forms_added: list[str]
    dropped_fields: list[str]
    record_id_field: str
    fields_before: int
    fields_after: int
    project_backup: Path | None
    uploaded: bool
    # Always empty on success: a non-empty list raises VerificationError first.
    discrepancies: list[Discrepancy] = field(default_factory=list)
    warnings: list[Finding] = field(default_factory=list)

    def __str__(self) -> str:
        verb = "Uploaded" if self.uploaded else "Plan only, nothing uploaded"
        lines = [
            f"{verb}.",
            f"  forms kept:   {', '.join(self.forms_kept) or '(none)'}",
            f"  forms added:  {', '.join(self.forms_added) or '(none)'}",
            f"  fields:       {self.fields_before} -> {self.fields_after}",
            f"  dropped:      {', '.join(self.dropped_fields) or '(none)'}",
            f"  backup:       {self.project_backup or '(none written)'}",
        ]
        return "\n".join(lines)


def _forms_of(records: Sequence[Mapping[str, str]]) -> list[str]:
    return list(dict.fromkeys(r["form_name"] for r in records))


def _describe_discrepancies(items: Sequence[Discrepancy], limit: int = 20) -> str:
    lines = [
        f"  {d.field_name}: {d.column}: sent {d.sent!r}, stored {d.returned!r}"
        for d in items[:limit]
    ]
    if len(items) > limit:
        lines.append(f"  ... and {len(items) - limit} more")
    return "\n".join(lines)


def _state_after_failed_import(
    project,
    sent: Sequence[Mapping[str, str]],
    before: Sequence[Mapping[str, str]],
    backup: Path | None,
    cause: BaseException,
) -> RcolError:
    """Re-export and report the project's ACTUAL state; never guess."""
    backup_note = (
        f"The pre-upload dictionary is saved at {backup}."
        if backup
        else "No backup was written (backup=False)."
    )
    head = f"The import raised {type(cause).__name__}: {cause}. "
    try:
        now = read_dictionary(project)
    except Exception as exc:
        return RcolError(
            head
            + "rcol could not re-export the dictionary to check "
            f"({type(exc).__name__}: {exc}), so whether the import applied is "
            "UNKNOWN. Inspect the project in REDCap before doing anything else. "
            + backup_note
        )
    if now == list(before):
        verdict = "The project's dictionary is unchanged: the import did not apply."
    elif not verify_import(sent, now):
        verdict = "The import DID apply in full despite the error."
    else:
        verdict = "The project's dictionary matches neither the old nor the new one."
    return RcolError(
        f"{head}{verdict} Forms in the project now: {_forms_of(now)}. {backup_note}"
    )


def add_instruments(
    project,
    instruments: Instrument | Sequence[Instrument],
    *,
    plan_only: bool = False,
    backup: bool = True,
    backup_dir: str | Path = ".",
    on_record_id: str = "drop",
    allow_longitudinal: bool = False,
) -> UploadResult:
    """Add ``instruments`` to ``project``, keeping every form already there."""
    if isinstance(instruments, Instrument):
        instruments = [instruments]
    instruments = list(instruments)
    if not instruments:
        raise RcolError(
            "No instruments were given. Refusing: a metadata import of an "
            "unchanged dictionary is a full write for no benefit. "
            "Nothing was uploaded."
        )

    assert_writable(project, allow_longitudinal=allow_longitudinal)

    keyed: dict[str, Instrument] = {}
    for i, ins in enumerate(instruments):
        keyed[ins.name if ins.name not in keyed else f"{ins.name}#{i}"] = ins
    findings = check(keyed)
    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warning"]
    if errors:
        raise RcolError(
            "Instrument check found errors:\n"
            f"{format_findings(errors)}\nNothing was uploaded."
        )

    existing = read_dictionary(project)
    merged = merge(
        existing,
        instruments,
        record_id=record_id_field(existing),
        on_record_id=on_record_id,
    )

    def result(path: Path | None, uploaded: bool, disc: list[Discrepancy]) -> UploadResult:
        return UploadResult(
            records=merged.records,
            forms_kept=merged.forms_kept,
            forms_added=merged.forms_added,
            dropped_fields=merged.dropped_fields,
            record_id_field=merged.record_id_field,
            fields_before=merged.fields_before,
            fields_after=merged.fields_after,
            project_backup=path,
            uploaded=uploaded,
            discrepancies=disc,
            warnings=warnings,
        )

    if plan_only:
        return result(None, False, [])

    backup_path: Path | None = None
    if backup:
        try:
            backup_path = backup_dictionary(project, backup_dir)
        except Exception as exc:
            raise RcolError(
                f"Could not write the backup ({type(exc).__name__}: {exc}); "
                "aborting because an upload that cannot be undone is worse than "
                "none. Nothing was uploaded."
            ) from exc

    sent = normalise_all(merged.records)
    try:
        project.import_metadata(sent, import_format="json")
    except Exception as exc:
        # Once the POST may have gone out, ANY failure leaves a state the
        # researcher cannot infer, so always re-export and report it.
        report = _state_after_failed_import(project, sent, existing, backup_path, exc)
        raise report from exc

    # Re-export through export_metadata only: PyCap's memoised properties are stale now.
    try:
        returned = read_dictionary(project)
    except Exception as exc:
        raise VerificationError(
            "The import was sent but rcol could not re-export the dictionary to "
            f"verify it ({type(exc).__name__}: {exc}). Check the project in "
            "REDCap before collecting data. "
            + (f"Backup of the old dictionary: {backup_path}." if backup_path
               else "No backup was written (backup=False).")
        ) from exc
    discrepancies = verify_import(sent, returned)
    if discrepancies:
        raise VerificationError(
            "The upload is written, but REDCap stored something other than what "
            f"rcol sent ({len(discrepancies)} difference(s)):\n"
            f"{_describe_discrepancies(discrepancies)}\n"
            + (f"Backup of the old dictionary: {backup_path} "
               "(restore with rcol.restore_dictionary)."
               if backup_path else "No backup was written (backup=False).")
            + " Do not collect data against this dictionary until resolved."
        )
    return result(backup_path, True, discrepancies)
