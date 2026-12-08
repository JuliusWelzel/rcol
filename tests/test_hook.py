"""Tests for the warn-only pre-commit hook in scripts/rcol_check_hook.py."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import rcol_check_hook as hook  # noqa: E402


def test_hook_returns_zero_even_with_findings(capsys: pytest.CaptureFixture[str]) -> None:
    """The hook must never block a commit, whatever check() reports."""
    assert hook.main([]) == 0


def test_hook_prints_its_report(capsys: pytest.CaptureFixture[str]) -> None:
    """The hook prints a header so the verbose pre-commit output is recognisable."""
    hook.main([])
    out = capsys.readouterr().out
    assert "rcol check" in out


def test_hook_returns_zero_when_check_raises(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A broken check must not make the repo uncommittable."""
    monkeypatch.setattr(hook._check, "check", lambda *a, **k: 1 / 0)
    assert hook.main([]) == 0
    assert "could not run" in capsys.readouterr().out


def test_config_marks_the_rcol_hook_verbose_and_never_failing() -> None:
    """verbose and always_run are what make the warn-only report visible."""
    import yaml

    cfg = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    local = next(r for r in cfg["repos"] if r["repo"] == "local")
    h = next(x for x in local["hooks"] if x["id"] == "rcol-check")
    assert h["verbose"] is True and h["always_run"] is True
