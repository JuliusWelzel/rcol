"""Guard: the destructive `import_metadata` recipe must not survive in user-facing docs."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
# docs/superpowers holds the plan, design and probe results, which must KEEP the
# word `import_metadata` — they describe the call. They are internal: mkdocs.yml
# excludes them from the site, and only user-facing docs are watched here.
WATCHED = sorted(
    [REPO / "README.md"]
    + [p for p in (REPO / "docs").rglob("*.md") if "superpowers" not in p.parts]
    + list(REPO.glob("tutorial_*.py"))
)


# The migration sections must show the OLD recipe next to the new one, so that
# someone whose saved script fails can recognise it. Those blocks, and only
# those, are fenced with these markers and exempt from the check below.
LEGACY = re.compile(
    r"<!-- legacy-recipe:start -->.*?<!-- legacy-recipe:end -->", re.DOTALL
)
MIGRATION_PAGES = (REPO / "README.md", REPO / "docs" / "setup" / "upload-instruments.md")


def _outside_legacy(path: Path) -> str:
    return LEGACY.sub("", path.read_text(encoding="utf-8"))


def test_watched_files_were_found() -> None:
    assert len(WATCHED) >= 12


def test_superpowers_docs_are_not_watched() -> None:
    assert not any("superpowers" in p.parts for p in WATCHED)


@pytest.mark.parametrize("path", WATCHED, ids=lambda p: p.name)
def test_no_direct_import_metadata_call(path: Path) -> None:
    """The destructive recipe must not survive in docs or tutorials."""
    assert "import_metadata" not in _outside_legacy(path)


@pytest.mark.parametrize("path", MIGRATION_PAGES, ids=lambda p: p.name)
def test_migration_pages_show_the_old_recipe_beside_the_new(path: Path) -> None:
    """The exemption is earned: each migration page really carries the old recipe."""
    text = path.read_text(encoding="utf-8")
    regions = LEGACY.findall(text)
    assert regions, f"{path.name} lost its legacy-recipe block"
    assert "rcol.add_instruments" in text
    # Bound the fence: it may not be widened until it exempts the whole page.
    for region in regions:
        assert "import_metadata" in region, f"{path.name}: fence holds no legacy recipe"
        assert len(region) < 700, f"{path.name}: legacy fence is too long ({len(region)})"
    assert len("".join(regions)) < len(text) / 4


class _FakeProject:
    """Empty development project that fails the test if anything is written."""

    def __init__(self) -> None:
        self.writes = 0

    def export_project_info(self) -> dict[str, int]:
        return {"in_production": 0, "is_longitudinal": 0}

    def export_metadata(self) -> list[dict[str, str]]:
        return []

    def import_metadata(self, records, import_format=None) -> int:
        self.writes += 1
        return len(records)


@pytest.mark.parametrize(
    "path", sorted(REPO.glob("tutorial_*.py")), ids=lambda p: p.name
)
@pytest.mark.parametrize("failure", [EOFError, KeyboardInterrupt])
def test_tutorial_treats_no_answer_as_no(
    path: Path, failure: type[BaseException], monkeypatch, capsys
) -> None:
    """Empty stdin or Ctrl-C at the prompt means no: exit cleanly, upload nothing."""
    import builtins
    import runpy

    import rcol

    project = _FakeProject()
    monkeypatch.setattr(rcol, "connect", lambda *a, **k: project)

    def no_answer(*_args):
        raise failure

    monkeypatch.setattr(builtins, "input", no_answer)
    runpy.run_path(str(path))  # must not raise
    assert project.writes == 0
    assert "Nothing was uploaded." in capsys.readouterr().out


TITLED_PY_BLOCK = re.compile(r'^```python title="([^"]+\.py)"\n(.*?)^```', re.DOTALL | re.MULTILINE)
SAVED_SCRIPTS = ("upload_instruments.py", "upload_selected.py", "setup_complete_project.py")


def _saved_script_blocks() -> dict[str, str]:
    found: dict[str, str] = {}
    for path in WATCHED:
        if path.suffix == ".md":
            for title, body in TITLED_PY_BLOCK.findall(path.read_text(encoding="utf-8")):
                found[title] = body
    return found


@pytest.mark.parametrize("title", SAVED_SCRIPTS)
def test_named_saved_scripts_exist(title: str) -> None:
    """Canary: the named snippets were found (so the prompt test below is not vacuous)."""
    assert title in _saved_script_blocks()


def test_saved_scripts_that_upload_ask_first_and_survive_empty_stdin() -> None:
    """A snippet researchers are told to save is a script. If it really uploads
    (an add_instruments call without plan_only=True), it must prompt, and the prompt
    must treat end-of-input and Ctrl-C as no. Deleting the prompt fails this."""
    checked = 0
    for title, body in _saved_script_blocks().items():
        calls = [
            line for line in body.splitlines()
            if "add_instruments(" in line and "plan_only=True" not in line
        ]
        if not calls:
            continue
        checked += 1
        assert "input(" in body, f"{title}: uploads without asking"
        assert "EOFError" in body and "KeyboardInterrupt" in body, f"{title}: prompt crashes on empty stdin"
    assert checked >= 3


def test_mkdocs_excludes_the_internal_superpowers_docs() -> None:
    assert re.search(r"exclude_docs:\s*\|?\s*\n\s+superpowers/", (REPO / "mkdocs.yml").read_text())
