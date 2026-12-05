"""Public surface of the rcol package.

Re-exports only. Importing rcol does not import the instrument modules
(which need PyCap); check.discover() loads them lazily.
"""

from __future__ import annotations

from rcol._check import Finding, check, format_findings, mangle

__version__ = "0.0.9"

__all__ = ["Finding", "__version__", "check", "format_findings", "mangle"]
