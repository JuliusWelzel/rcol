"""Pre-commit hook: print rcol's instrument check report. Warns, never blocks."""

from __future__ import annotations

import sys
from collections.abc import Sequence

try:
    from rcol import _check
except Exception as exc:  # a broken import must not make the repo uncommittable
    _check = None
    _IMPORT_ERROR: Exception | None = exc
else:
    _IMPORT_ERROR = None


def main(argv: Sequence[str] | None = None) -> int:
    """Run check() and print the report. Always returns 0."""
    print("rcol check: validating the bundled instruments (warnings only)")
    try:
        if _check is None:
            raise _IMPORT_ERROR  # type: ignore[misc]
        findings = _check.check()
        print(_check.format_findings(findings))
        errors = sum(f.severity == "error" for f in findings)
        warnings = sum(f.severity == "warning" for f in findings)
        print(f"rcol check: {errors} error(s), {warnings} warning(s); not blocking this commit")
    except Exception as exc:
        print(f"rcol check could not run: {exc!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
