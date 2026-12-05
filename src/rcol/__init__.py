"""Public surface of the rcol package.

Re-exports only. Importing rcol does not import the instrument modules
(which need PyCap); _check.discover() loads them lazily.
"""

from __future__ import annotations

from rcol._check import Finding, check, format_findings, mangle
from rcol._project import backup_dictionary, connect, restore_dictionary
from rcol.errors import (
    DuplicateFieldError,
    FormExistsError,
    MissingDependencyError,
    ProjectStatusError,
    RcolError,
    SchemaError,
    VerificationError,
)
from rcol.instrument import Instrument
from rcol._verify import Discrepancy
from rcol.upload import UploadResult, add_instruments

__version__ = "1.0.0"

__all__ = [
    "Discrepancy",
    "DuplicateFieldError",
    "Finding",
    "FormExistsError",
    "Instrument",
    "MissingDependencyError",
    "ProjectStatusError",
    "RcolError",
    "SchemaError",
    "UploadResult",
    "VerificationError",
    "__version__",
    "add_instruments",
    "backup_dictionary",
    "check",
    "connect",
    "format_findings",
    "mangle",
    "restore_dictionary",
]
