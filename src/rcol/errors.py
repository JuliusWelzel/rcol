"""Exception hierarchy for rcol. Nothing else lives here.

Every message raised under :class:`RcolError` states plainly whether anything
was uploaded to REDCap.
"""

from __future__ import annotations


class RcolError(Exception):
    """Base class for every error rcol raises on purpose."""


class SchemaError(RcolError, ValueError):
    """A record does not fit the canonical 18-key schema. Nothing was uploaded."""


class FormExistsError(RcolError):
    """The form already exists in the project and was not asked to be replaced."""


class DuplicateFieldError(RcolError):
    """A field name would collide with one already in the project."""


class MissingDependencyError(RcolError):
    """A field references one that is neither in the project nor in the upload."""


class ProjectStatusError(RcolError):
    """The project is in a state rcol refuses to write to."""


class VerificationError(RcolError):
    """The dictionary REDCap holds after an import is not what was sent."""


__all__ = [
    "DuplicateFieldError",
    "FormExistsError",
    "MissingDependencyError",
    "ProjectStatusError",
    "RcolError",
    "SchemaError",
    "VerificationError",
]
