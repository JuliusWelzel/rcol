"""Project I/O and state checks for the additive upload.

PyCap memoises ``project.metadata``, ``project.forms``, ``project.field_names``,
``project.def_field`` and ``project.is_longitudinal`` on first access and
``import_metadata`` does not invalidate them, so this module never reads them.
Everything is derived from a fresh ``export_metadata()`` or
``export_project_info()`` call.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from rcol._schema import normalise_all
from rcol._verify import describe_discrepancies, verify_import
from rcol.errors import ProjectStatusError, RcolError, VerificationError

if TYPE_CHECKING:
    import redcap

# Preferred spelling first; the second is what existing users already have set.
API_URL_VARS = ("REDCAP_API_URL", "RC_API_URL")
API_TOKEN_VARS = ("REDCAP_API_TOKEN", "RC_API_KEY")


def _from_env(names: tuple[str, ...]) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return None


def connect(api_url: str | None = None, token: str | None = None) -> redcap.Project:
    """Open a PyCap project; arguments default to the environment (or a ``.env``)."""
    from dotenv import find_dotenv, load_dotenv

    # usecwd=True: the default search starts at this file, i.e. site-packages.
    load_dotenv(find_dotenv(usecwd=True))
    api_url = api_url or _from_env(API_URL_VARS)
    token = token or _from_env(API_TOKEN_VARS)
    for value, names in ((api_url, API_URL_VARS), (token, API_TOKEN_VARS)):
        if not value:
            raise RcolError(
                f"No REDCap value found: set {names[0]} (or the older {names[1]}) "
                "in the environment or a .env file, or pass it explicitly. "
                "Nothing was uploaded."
            )
    import redcap

    return redcap.Project(api_url, token)


def read_dictionary(project) -> list[dict[str, str]]:
    """The project's current data dictionary, normalised, from a fresh export."""
    return normalise_all(project.export_metadata())


def record_id_field(records: Sequence[Mapping[str, str]]) -> str | None:
    """Name of the record-ID field: positional, first field of the first instrument."""
    if not records:
        return None
    return records[0]["field_name"]


def assert_writable(project, *, allow_longitudinal: bool = False) -> None:
    """Raise ProjectStatusError unless the project is a writable development project."""
    try:
        info = project.export_project_info()
        in_production = info["in_production"]
        is_longitudinal = info["is_longitudinal"]
    # Fail closed, deliberately broad: an upload that cannot establish the
    # project is safe to write must not proceed. Do not narrow this except.
    except Exception as exc:
        raise ProjectStatusError(
            "Could not read the project status via the export_project_info API "
            "right (a metadata-only token may lack it), so rcol cannot tell "
            f"whether the project is in production ({type(exc).__name__}: {exc}). "
            "Nothing was uploaded."
        ) from exc
    if not _is_off(in_production):
        raise ProjectStatusError(
            "The project is in production. rcol has no upload path for a "
            "production project; make the change in the REDCap Online Designer. "
            "Nothing was uploaded."
        )
    if not allow_longitudinal and not _is_off(is_longitudinal):
        raise ProjectStatusError(
            "The project is longitudinal; rcol does not map instruments to "
            "events. Pass allow_longitudinal=True to upload anyway. "
            "Nothing was uploaded."
        )


def _is_off(value: object) -> bool:
    """True only for a known-false flag (0, "0", False); anything else, even
    None or "", counts as set. Fail closed: an unreadable flag must refuse."""
    return value is False or (not isinstance(value, bool) and value in (0, "0"))


def backup_dictionary(project, backup_dir: str | Path) -> Path:
    """Write the current dictionary to a timestamped JSON file and return its path."""
    records = read_dictionary(project)
    directory = Path(backup_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    path = directory / f"redcap_dictionary_{stamp}.json"
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def restore_dictionary(
    project, path: str | Path, *, allow_longitudinal: bool = True
) -> int:
    """Put back a backup written by :func:`backup_dictionary`; return its length.

    Runs the same guards as ``add_instruments`` minus the merge: the file is
    re-canonicalised (``SchemaError`` if it is not a data dictionary, and a
    key-sorted copy is put back in column order, because REDCap reads the
    payload positionally), a production project is refused, and what REDCap
    stored is verified against what was sent (``VerificationError``).

    A restore replaces the whole dictionary: forms added since the backup are
    removed again, with their data. ``allow_longitudinal`` defaults to True
    because undoing an upload should work on the project the upload went to.
    """
    records = normalise_all(json.loads(Path(path).read_text(encoding="utf-8")))
    assert_writable(project, allow_longitudinal=allow_longitudinal)
    project.import_metadata(records, import_format="json")
    discrepancies = verify_import(records, read_dictionary(project))
    if discrepancies:
        raise VerificationError(
            "The restore is written, but REDCap stored something other than what "
            f"rcol sent ({len(discrepancies)} difference(s)):\n"
            f"{describe_discrepancies(discrepancies)}\n"
            f"The file restored was {path}. Do not collect data against this "
            "dictionary until resolved."
        )
    return len(records)
