#!/usr/bin/env python3
"""Settle rcol's open REDCap questions against a real server.

This script answers, empirically, the questions the rcol additive-upload design
could not settle from documentation:

  Q1  Does the metadata API ENFORCE field-name rules, or silently mangle names?
  Q2  Is a format=json metadata payload keyed by NAME or read POSITIONALLY?
  Q3  What happens to an OMITTED key in a JSON record?
  Q4  What happens to an UNKNOWN key in a JSON record?
  Q5  Does an import DELETE forms that are absent from the payload?
  Q6  Does the key `choices` work, or must it be `select_choices_or_calculations`?
  Q7  What is the real maximum field-name length?
  Q8  Is the record-ID field positional (first field of the first form)?
  Q9  Does REDCap return a real instrument byte-identical (round-trip fidelity)?

HOW IT WORKS
    Every probe replaces the project's entire data dictionary, re-exports it,
    and diffs what came back against what was sent. That is the only way to see
    silent mangling.

    *** THIS SCRIPT DESTROYS THE DATA DICTIONARY OF THE PROJECT IT RUNS AGAINST. ***

    It therefore refuses to run unless ALL of these hold:
      - the project is in Development status (not Production),
      - the project contains zero records,
      - you confirm by typing the project's exact title.

    A full JSON backup of the dictionary is written BEFORE anything is imported,
    and the dictionary is restored in a finally block even if a probe crashes.
    If the restore itself fails, the backup path is printed loudly.

USAGE
    export REDCAP_API_URL="https://redcapdev.uol.de/api/"
    export REDCAP_API_TOKEN="..."        # a token for a THROWAWAY project
    uv run python scripts/probe_redcap.py

    Options:
      --dry-run     print every payload, contact nothing
      --yes         skip the typed confirmation (still enforces the safety checks)
      --out PATH    where to write the JSON report (default: probe_results.json)
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable

try:
    import redcap
except ImportError:
    sys.exit("PyCap is not installed.  Try:  uv run --with PyCap python scripts/probe_redcap.py")

# REDCap's 18 data-dictionary columns, in REDCap's own order.
CANONICAL = (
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
)

PROBE_FORM = "rcol_probe"


# ---------------------------------------------------------------- helpers


def field(name: str, form: str = PROBE_FORM, **overrides: str) -> dict[str, str]:
    """A complete 18-key record, every key present, canonical order."""
    rec = {key: "" for key in CANONICAL}
    rec["field_name"] = name
    rec["form_name"] = form
    rec["field_type"] = "text"
    rec["field_label"] = name
    rec.update(overrides)
    return {key: rec[key] for key in CANONICAL}


def record_id_field() -> dict[str, str]:
    """REDCap requires a first field to act as the record ID."""
    return field("record_id", form=PROBE_FORM, field_label="Record ID")


def by_name(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(r.get("field_name", "")): r for r in records}


def forms_in(records: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for r in records:
        form = str(r.get("form_name", ""))
        if form and form not in seen:
            seen.append(form)
    return seen


# ---------------------------------------------------------------- the runner


class Probe:
    """Imports a dictionary, re-exports it, and records exactly what came back."""

    def __init__(self, project: Any, dry_run: bool) -> None:
        self.project = project
        self.dry_run = dry_run
        self.results: list[dict[str, Any]] = []

    def attempt(self, payload: list[dict[str, Any]]) -> dict[str, Any]:
        """Import a payload. Never raises. Returns what happened."""
        if self.dry_run:
            return {"imported": None, "error": None, "dry_run": True,
                    "exported": None, "payload_json": json.dumps(payload)[:4000]}
        outcome: dict[str, Any] = {"imported": None, "error": None, "exported": None}
        try:
            outcome["imported"] = self.project.import_metadata(payload, import_format="json")
        except redcap.RedcapError as exc:
            # The raw server body is the interesting part — REDCap's wording is
            # per-server (replaceable .ini language files), so capture it verbatim.
            outcome["error"] = str(exc)[:4000]
        except Exception as exc:  # noqa: BLE001 - a transport failure is also a result
            outcome["error"] = f"{type(exc).__name__}: {exc}"[:4000]
        try:
            outcome["exported"] = self.project.export_metadata()
        except Exception as exc:  # noqa: BLE001
            outcome["export_error"] = f"{type(exc).__name__}: {exc}"
        return outcome

    def run(self, qid: str, question: str, body: Callable[[], dict[str, Any]]) -> None:
        print(f"\n--- {qid}: {question}")
        try:
            finding = body()
        except Exception as exc:  # noqa: BLE001 - one probe must not kill the rest
            finding = {"verdict": "PROBE CRASHED", "detail": f"{type(exc).__name__}: {exc}"}
        finding.update({"id": qid, "question": question})
        self.results.append(finding)
        print(f"    => {finding.get('verdict')}")
        if finding.get("detail"):
            for line in str(finding["detail"]).splitlines():
                print(f"       {line}")


# ---------------------------------------------------------------- the probes


def probe_q1_name_enforcement(p: Probe) -> dict[str, Any]:
    """Each bad name goes in its own import, so one rejection cannot mask another."""
    cases = {
        "umlaut": "sexualitaet_ue_über",
        "space": "bad name",
        "uppercase": "BadName",
        "hyphen": "bad-name",
        "leading_digit": "1field",
        "trailing_underscore": "trailing_",
        "double_underscore": "a__b",
        "reserved_new": "new",
        "reserved_class": "class",
        "reserved_submit": "submit",
        "redcap_prefix": "redcap_test",
        "complete_suffix": f"{PROBE_FORM}_complete",
    }
    detail: dict[str, Any] = {}
    for label, name in cases.items():
        payload = [record_id_field(), field(name)]
        out = p.attempt(payload)
        if out.get("dry_run"):
            detail[label] = {"sent": name, "dry_run": True}
            continue
        returned = by_name(out["exported"] or {})
        if out["error"]:
            detail[label] = {"sent": name, "outcome": "REJECTED", "server_said": out["error"]}
        elif name in returned:
            detail[label] = {"sent": name, "outcome": "ACCEPTED VERBATIM"}
        else:
            landed = [n for n in returned if n != "record_id"]
            detail[label] = {"sent": name, "outcome": "SILENTLY MANGLED", "became": landed}

    if p.dry_run:
        return {"verdict": "dry run", "detail": json.dumps(detail, indent=2, ensure_ascii=False)}

    outcomes = {v.get("outcome") for v in detail.values() if isinstance(v, dict)}
    if "SILENTLY MANGLED" in outcomes:
        verdict = "DANGER: at least one bad name was silently rewritten, not rejected"
    elif outcomes == {"REJECTED"}:
        verdict = "REDCap rejects every malformed name — rcol's validator is a convenience"
    elif "ACCEPTED VERBATIM" in outcomes:
        verdict = "REDCap accepted at least one name rcol considers invalid"
    else:
        verdict = "inconclusive"
    return {"verdict": verdict, "detail": json.dumps(detail, indent=2, ensure_ascii=False)}


def probe_q2_name_or_position(p: Probe) -> dict[str, Any]:
    """Scramble the key order. If REDCap reads by name, values stay put."""
    marked = field("scramble_probe", field_label="THE_LABEL", field_note="THE_NOTE")
    # Swap only field_label (slot 5) and field_note (slot 7), leaving field_name,
    # form_name and field_type in place. A full reversal would move field_name out
    # of slot 1, which a positional reader would reject for an empty name — and a
    # rejection tells us nothing about where the values landed.
    order = list(CANONICAL)
    order[4], order[6] = order[6], order[4]
    scrambled = {key: marked[key] for key in order}
    payload = [record_id_field(), scrambled]
    out = p.attempt(payload)
    if out.get("dry_run"):
        return {"verdict": "dry run", "detail": json.dumps(payload, indent=2)}
    if out["error"]:
        return {"verdict": "REJECTED outright", "detail": out["error"]}
    got = by_name(out["exported"] or {}).get("scramble_probe")
    if got is None:
        return {"verdict": "field vanished", "detail": json.dumps(out["exported"], indent=2)[:2000]}
    if got.get("field_label") == "THE_LABEL" and got.get("field_note") == "THE_NOTE":
        verdict = "KEYED BY NAME — key order is irrelevant"
    elif got.get("field_label") == "THE_NOTE" and got.get("field_note") == "THE_LABEL":
        verdict = "POSITIONAL — key order decides, canonical order is mandatory"
    else:
        verdict = "NEITHER cleanly — inspect the detail before concluding anything"
    return {"verdict": verdict,
            "detail": f"sent key order: {list(scrambled)}\nfield_label came back as: "
                      f"{got.get('field_label')!r}\nfield_note came back as: {got.get('field_note')!r}"}


def probe_q3_omitted_keys(p: Probe) -> dict[str, Any]:
    minimal = {"field_name": "omitted_probe", "form_name": PROBE_FORM,
               "field_type": "text", "field_label": "Omitted"}
    out = p.attempt([record_id_field(), minimal])
    if out.get("dry_run"):
        return {"verdict": "dry run", "detail": json.dumps(minimal, indent=2)}
    if out["error"]:
        return {"verdict": "OMITTED KEYS REJECTED — all 18 are mandatory", "detail": out["error"]}
    got = by_name(out["exported"] or {}).get("omitted_probe")
    return {"verdict": "OMITTED KEYS ACCEPTED (treated as empty)" if got else "field vanished",
            "detail": json.dumps(got, indent=2, ensure_ascii=False) if got else None}


def probe_q4_unknown_key(p: Probe) -> dict[str, Any]:
    rec = field("unknown_key_probe")
    rec["field_comment"] = "this key does not exist in REDCap"
    out = p.attempt([record_id_field(), rec])
    if out.get("dry_run"):
        return {"verdict": "dry run", "detail": json.dumps(rec, indent=2)}
    if out["error"]:
        return {"verdict": "UNKNOWN KEY REJECTED", "detail": out["error"]}
    got = by_name(out["exported"] or {}).get("unknown_key_probe")
    return {"verdict": "UNKNOWN KEY SILENTLY IGNORED" if got else "field vanished",
            "detail": json.dumps(got, indent=2, ensure_ascii=False) if got else None}


def probe_q5_absent_forms_deleted(p: Probe) -> dict[str, Any]:
    """The question the whole rcol redesign exists to answer. Confirm it directly."""
    two = [record_id_field(), field("keep_me"), field("drop_me", form="rcol_probe_second")]
    first = p.attempt(two)
    if first.get("dry_run"):
        return {"verdict": "dry run", "detail": json.dumps(two, indent=2)}
    if first["error"]:
        return {"verdict": "setup import failed", "detail": first["error"]}
    before = forms_in(first["exported"] or [])

    one = [record_id_field(), field("keep_me")]
    second = p.attempt(one)
    if second["error"]:
        return {"verdict": "second import failed", "detail": second["error"]}
    after = forms_in(second["exported"] or [])

    gone = [f for f in before if f not in after]
    verdict = (f"CONFIRMED DESTRUCTIVE — absent forms deleted: {gone}" if gone
               else "NOT destructive — absent forms survived (unexpected!)")
    return {"verdict": verdict, "detail": f"forms before: {before}\nforms after:  {after}"}


def probe_q6_choices_key(p: Probe) -> dict[str, Any]:
    """Decisive for rcol: its column 6 is named `choices`, REDCap's is not."""
    options = "1, ja | 2, nein"
    wrong = field("choices_key_probe", field_type="radio")
    del wrong["select_choices_or_calculations"]
    wrong["choices"] = options
    out = p.attempt([record_id_field(), wrong])
    if out.get("dry_run"):
        return {"verdict": "dry run", "detail": json.dumps(wrong, indent=2, ensure_ascii=False)}
    if out["error"]:
        return {"verdict": "`choices` REJECTED — the rename is mandatory and loud",
                "detail": out["error"]}
    got = by_name(out["exported"] or {}).get("choices_key_probe") or {}
    landed = got.get("select_choices_or_calculations", "")
    if landed == options:
        verdict = "`choices` WORKED — REDCap accepted the alias (surprising; do not rely on it)"
    else:
        verdict = ("DANGER: `choices` accepted but OPTIONS SILENTLY LOST — "
                   "exactly the failure mode the rename prevents")
    return {"verdict": verdict,
            "detail": f"sent under key 'choices': {options!r}\n"
                      f"select_choices_or_calculations came back as: {landed!r}"}


def probe_q7_max_length(p: Probe) -> dict[str, Any]:
    detail: dict[str, Any] = {}
    longest_ok = 0
    for length in (26, 27, 30, 40, 64, 100, 101, 128, 255):
        name = "a" + "b" * (length - 1)
        out = p.attempt([record_id_field(), field(name)])
        if out.get("dry_run"):
            detail[length] = "dry_run"
            continue
        if out["error"]:
            detail[length] = {"outcome": "REJECTED", "server_said": out["error"][:300]}
            continue
        returned = by_name(out["exported"] or {})
        if name in returned:
            detail[length] = {"outcome": "ACCEPTED"}
            longest_ok = max(longest_ok, length)
        else:
            landed = [n for n in returned if n != "record_id"]
            detail[length] = {"outcome": "TRUNCATED/MANGLED", "became": landed,
                              "became_length": [len(n) for n in landed]}
    if p.dry_run:
        return {"verdict": "dry run", "detail": json.dumps(detail, indent=2)}
    return {"verdict": f"longest field name accepted verbatim: {longest_ok} characters",
            "detail": json.dumps(detail, indent=2)}


def probe_q8_record_id_positional(p: Probe) -> dict[str, Any]:
    """Import a dictionary whose first field is NOT called record_id."""
    payload = [field("subject", field_label="Record ID"), field("something_else")]
    out = p.attempt(payload)
    if out.get("dry_run"):
        return {"verdict": "dry run", "detail": json.dumps(payload, indent=2)}
    if out["error"]:
        return {"verdict": "REJECTED", "detail": out["error"]}
    exported = out["exported"] or []
    first = str(exported[0].get("field_name", "")) if exported else "<empty>"
    # A fresh Project re-derives def_field; the old object has it memoised.
    fresh = redcap.Project(p.project.url, p.project.token)
    return {"verdict": f"first exported field is {first!r}; PyCap def_field is {fresh.def_field!r}",
            "detail": "If these agree and neither is 'record_id', the record-ID field is "
                      "positional — the first field of the first form — and rcol must pin "
                      "that ordering explicitly."}


def probe_q9_round_trip_fidelity(p: Probe) -> dict[str, Any]:
    """Does REDCap store a real instrument byte-identically?

    rcol's `verify_import` demands exact equality on all 18 columns and raises
    `VerificationError` on any difference -- AFTER the dictionary has been
    written. If REDCap normalises German text, a choice list or a multi-line
    calc, every real upload would end that way. Nothing measured this before.

    `instruments.fal` and `rtg.aachener_aphasia_test` together carry the risky
    content: non-ASCII cells, an embedded newline, and pipe-separated choices.
    """
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
        from rcol._verify import verify_import
        from rcol.instruments import fal
        from rcol.rtg import aachener_aphasia_test
    except Exception as exc:  # noqa: BLE001
        return {"verdict": "could not import rcol", "detail": f"{type(exc).__name__}: {exc}"}

    # aachener_aphasia_test has a calc over [dob]. REDCap refuses a dictionary
    # whose calc equations reference variables not in it, so the provider field
    # must travel with it -- the same dependency rcol's `requires` encodes.
    sent = [record_id_field(), field("dob", field_type="text")]
    for inst in (fal, aachener_aphasia_test):
        for rec in inst.records():
            if rec["field_name"] != "record_id":
                sent.append(dict(rec))

    out = p.attempt(sent)
    if out.get("dry_run"):
        risky = sum(1 for r in sent for v in r.values() if "\n" in v or not v.isascii())
        return {"verdict": "dry run",
                "detail": f"would send {len(sent)} fields; {risky} cells carry "
                          f"non-ASCII text or an embedded newline"}
    if out["error"]:
        return {"verdict": "REJECTED -- could not import the instruments at all",
                "detail": out["error"]}

    discrepancies = verify_import(sent, out["exported"] or [])
    if not discrepancies:
        return {"verdict": "ROUND-TRIP IS EXACT -- verify_import is safe as written",
                "detail": f"{len(sent)} fields returned byte-identical"}
    detail = "\n".join(
        f"  {d.field_name}.{d.column}: sent {d.sent!r} -> returned {d.returned!r}"
        for d in discrepancies[:20])
    return {"verdict": f"REDCap NORMALISES {len(discrepancies)} cell(s) -- verify_import "
                       "needs a tolerance layer or every real upload will raise",
            "detail": detail}


PROBES: list[tuple[str, str, Callable[[Probe], dict[str, Any]]]] = [
    ("Q5", "Does an import delete forms absent from the payload?", probe_q5_absent_forms_deleted),
    ("Q2", "Is a JSON metadata payload keyed by name or positional?", probe_q2_name_or_position),
    ("Q6", "Does the key `choices` work instead of select_choices_or_calculations?", probe_q6_choices_key),
    ("Q1", "Does REDCap enforce field-name rules, or silently mangle?", probe_q1_name_enforcement),
    ("Q7", "What is the real maximum field-name length?", probe_q7_max_length),
    ("Q3", "What happens to an omitted key?", probe_q3_omitted_keys),
    ("Q4", "What happens to an unknown key?", probe_q4_unknown_key),
    ("Q8", "Is the record-ID field positional?", probe_q8_record_id_positional),
    ("Q9", "Does REDCap return a real instrument byte-identical?", probe_q9_round_trip_fidelity),
]


# ---------------------------------------------------------------- safety + main


def refuse_unless_safe(project: Any, assume_yes: bool) -> None:
    info = project.export_project_info()
    title = str(info.get("project_title", "<unknown>"))
    status = info.get("in_production")
    print(f"  project : {title}")
    print(f"  status  : {'PRODUCTION' if str(status) == '1' else 'Development'}")

    if str(status) == "1":
        sys.exit("\nREFUSING: this project is in Production. Use a throwaway Development project.")

    records = project.export_records(format_type="json")
    print(f"  records : {len(records)}")
    if records:
        sys.exit(f"\nREFUSING: this project holds {len(records)} record(s). "
                 "Every probe rewrites the dictionary, which would destroy them. "
                 "Use an empty project.")

    print("\n*** This will REPLACE the data dictionary of the project above, repeatedly. ***")
    if assume_yes:
        print("    --yes given, continuing.")
        return
    typed = input(f"    Type the project title to continue ({title!r}): ").strip()
    if typed != title:
        sys.exit("Title did not match. Nothing was changed.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true",
                    help="print every payload and contact nothing")
    ap.add_argument("--yes", action="store_true", help="skip the typed confirmation")
    ap.add_argument("--out", default="probe_results.json", help="where to write the report")
    ap.add_argument("--url", default=None)
    args = ap.parse_args()

    # Load .env the same way rcol.connect() does: find_dotenv defaults to
    # usecwd=False, which searches upward from THIS file rather than from where
    # the user ran it, so a project .env is never found without usecwd=True.
    try:
        from dotenv import find_dotenv, load_dotenv

        load_dotenv(find_dotenv(usecwd=True))
    except ImportError:
        pass

    if args.url is None:
        args.url = (os.environ.get("REDCAP_API_URL") or os.environ.get("RC_API_URL")
                    or "https://redcapdev.uol.de/api/")
    token = os.environ.get("REDCAP_API_TOKEN") or os.environ.get("RC_API_KEY")
    if not args.dry_run and not token:
        return int(bool(sys.stderr.write(
            "Set REDCAP_API_TOKEN (a token for a THROWAWAY Development project).\n"
            "Or run with --dry-run to inspect the payloads without contacting anything.\n")))

    if args.dry_run:
        print("DRY RUN — nothing will be sent.\n")
        probe = Probe(project=None, dry_run=True)
    else:
        print(f"Connecting to {args.url}")
        project = redcap.Project(args.url, token)
        refuse_unless_safe(project, args.yes)
        probe = Probe(project=project, dry_run=False)

    baseline: list[dict[str, Any]] | None = None
    backup_path = Path("dictionary_backup.json").resolve()
    if not args.dry_run:
        baseline = probe.project.export_metadata()
        backup_path.write_text(json.dumps(baseline, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\n  backup  : {backup_path}  ({len(baseline)} fields)")

    try:
        for qid, question, body in PROBES:
            probe.run(qid, question, lambda b=body: b(probe))
    finally:
        if baseline is not None:
            print("\nRestoring the original data dictionary...")
            try:
                n = probe.project.import_metadata(copy.deepcopy(baseline), import_format="json")
                print(f"  restored {n} fields.")
            except Exception as exc:  # noqa: BLE001
                print(f"\n  !! RESTORE FAILED: {type(exc).__name__}: {exc}")
                print(f"  !! Your dictionary is in a probe state. Restore it by hand from:")
                print(f"  !! {backup_path}")

    out_path = Path(args.out).resolve()
    out_path.write_text(json.dumps(probe.results, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n" + "=" * 72)
    print("SUMMARY")
    print("=" * 72)
    for r in probe.results:
        print(f"  {r['id']}  {r.get('verdict')}")
    print(f"\nFull report: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
