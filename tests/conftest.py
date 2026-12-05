"""Shared test doubles. No network, no mocking library."""

from __future__ import annotations

from rcol._check import mangle


class FakeProject:
    """Stands in for ``redcap.Project``; Task 8 reuses it for the upload tests."""

    def __init__(
        self,
        records: list[dict[str, str]] | None = None,
        in_production=0,
        is_longitudinal=False,
        project_info_raises: bool = False,
        import_raises: Exception | None = None,
        mangle_on_import: bool = False,
    ) -> None:
        self.records = list(records or [])
        self.in_production = in_production
        self.is_longitudinal = is_longitudinal
        self.project_info_raises = project_info_raises
        self.import_raises = import_raises
        self.mangle_on_import = mangle_on_import
        self.last_import: list[dict[str, str]] | None = None

    def export_metadata(self, format_type="json"):
        if self.last_import is not None and self.mangle_on_import:
            return [{**r, "field_name": mangle(r["field_name"])} for r in self.last_import]
        return self.last_import if self.last_import is not None else self.records

    def import_metadata(self, to_import, import_format="json"):
        if self.import_raises is not None:
            raise self.import_raises
        self.last_import = to_import
        return len(to_import)

    def export_project_info(self):
        if self.project_info_raises:
            raise RuntimeError("You do not have permissions to use this API method")
        return {
            "in_production": self.in_production,
            "is_longitudinal": int(bool(self.is_longitudinal)),
        }
