# GitLab Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move rcol from github.com/JuliusWelzel/rcol to gitlab.uni-oldenburg.de/woto4860/rcol, with CI, docs and links working there and GitHub archived.

**Architecture:** Plain `git push` of `main` to a new empty GitLab project; one `.gitlab-ci.yml` replaces both GitHub workflows; a link test keeps GitHub URLs from creeping back.

**Tech Stack:** git, GitLab CI (Docker `python:3.x` images), uv, pytest, MkDocs Material, `gh` CLI (GitHub side only).

**Spec:** `docs/superpowers/specs/2026-12-09-gitlab-migration-design.md`

## Global Constraints

- GitLab host: `gitlab.uni-oldenburg.de` (alias `gitlab.uol.de`; always write `gitlab.uni-oldenburg.de`, the address Julius gave).
- Project URL: `https://gitlab.uni-oldenburg.de/woto4860/rcol`, visibility **Public**. Username `woto4860`, given by Julius.
- Only `main` exists; no tags, releases, secrets or open PRs to migrate.
- Issue #13 ("Want to implement the REDCap multi-language tool") is the only issue carried over, by hand.
- Python matrix stays `3.10, 3.11, 3.12, 3.13, 3.14`; OS drops to Linux only.
- GitHub is **archived, never deleted**.
- Steps marked **(Julius)** need his browser/SSO or credentials; the agent never types tokens or passwords.

## Review Focus

1. **Uncommitted work left behind** — `CHANGELOG.md`, `src/rcol/_check.py`, `src/rcol/rtg.py`, `tests/test_check.py` must be in a commit before the first push; Task 1 checks `git status --porcelain` is empty.
2. **A GitHub link survives somewhere users click** — README, docs pages, `mkdocs.yml`, `pyproject.toml`, tutorial scripts; Task 4's `test_no_github_links` scans all of them.
3. **Legit third-party GitHub URLs must stay** — `.pre-commit-config.yaml` points at `github.com/pre-commit/pre-commit-hooks`; the link test bans only rcol's own URLs (`JuliusWelzel/rcol`, `your-org/rcol`, `juliuswelzel.github.io/rcol`).
4. **History mismatch after push** — Task 3 compares `git rev-list --count` on both remotes.
5. **Old clones and the PyPI page still point to GitHub** — the archived GitHub README carries a "moved" notice (Task 7); PyPI updates on the next release via `[project.urls]` (Task 4).

---

### Task 1: Commit pending work and sync GitHub

**Files:**
- Commit: `CHANGELOG.md`, `src/rcol/_check.py`, `src/rcol/rtg.py`, `tests/test_check.py`
- Commit: `docs/superpowers/specs/2026-12-09-gitlab-migration-design.md`, `docs/superpowers/plans/2026-12-09-gitlab-migration.md`

- [ ] **Step 1:** Run `uv run pytest` → all pass (the pending changes are tested work).
- [ ] **Step 2:** Show Julius `git diff --stat` and commit the four pending files with a message he confirms.
- [ ] **Step 3:** Commit the spec and plan: `docs: plan the move to gitlab.uni-oldenburg.de`.
- [ ] **Step 4:** `git push origin main`; then `git status --porcelain` → empty, `git status -sb` → `## main...origin/main` with no ahead/behind.

### Task 2: Create the GitLab project and access (Julius)

- [ ] **Step 1 (Julius):** Log in at `https://gitlab.uni-oldenburg.de`, *New project → Create blank project*, name `rcol`, personal namespace, visibility **Public**, **untick "Initialize repository with a README"**. Report the username.
- [ ] **Step 2 (Julius):** Report whether the project sidebar shows *Deploy → Pages*, and whether *Settings → CI/CD → Runners* lists shared runners that are enabled.
- [ ] **Step 3:** With Julius's OK, generate `~/.ssh/id_uol` (`ssh-keygen -t ed25519 -f ~/.ssh/id_uol -C "rcol gitlab.uni-oldenburg.de"`, no passphrase only if he says so) and add to `~/.ssh/config`:
  ```
  Host gitlab.uni-oldenburg.de
      IdentityFile ~/.ssh/id_uol
      IdentitiesOnly yes
  ```
- [ ] **Step 4 (Julius):** Paste `~/.ssh/id_uol.pub` into GitLab *Preferences → SSH Keys*.
- [ ] **Step 5:** `ssh -T git@gitlab.uni-oldenburg.de` → `Welcome to GitLab, @woto4860!`

### Task 3: Push the history to GitLab

- [ ] **Step 1:** `git remote add gitlab git@gitlab.uni-oldenburg.de:woto4860/rcol.git`
- [ ] **Step 2:** `git push -u gitlab main`
- [ ] **Step 3:** `git fetch gitlab && git rev-list --count gitlab/main` equals `git rev-list --count origin/main`, and `git rev-parse gitlab/main` equals `git rev-parse origin/main`.
- [ ] **Step 4 (Julius):** In GitLab *Settings → Repository → Branch rules*, confirm `main` is the default and protected.

### Task 4: Point every link at GitLab

**Files:**
- Create: `tests/test_links.py`
- Modify: `README.md:3` (badge), `README.md:9` ("Tested on"), `README.md:65` (walkthrough link), `README.md:212` (PR → merge request, GitLab CI, Linux), `README.md:218` (clone URL)
- Modify: `docs/setup/troubleshooting.md:282`, `docs/setup/index.md:55` (issue links → `https://gitlab.uni-oldenburg.de/woto4860/rcol/-/issues`, "GitHub" → "GitLab")
- Modify: `mkdocs.yml` — `site_url` (docs URL from Task 5's hosting decision), add `repo_url: https://gitlab.uni-oldenburg.de/woto4860/rcol` and `repo_name: rcol`
- Modify: `pyproject.toml` — add `[project.urls]` with `Homepage`, `Source`, `Issues`, `Documentation`

- [ ] **Step 1: Write the failing test** in `tests/test_links.py`:
  ```python
  BANNED = ("github.com/JuliusWelzel/rcol", "github.com/your-org/rcol", "juliuswelzel.github.io/rcol")
  # FILES: README.md, mkdocs.yml, pyproject.toml, *.py at repo root,
  # docs/**/*.md excluding docs/superpowers/**
  @pytest.mark.parametrize("path", FILES, ids=str)
  def test_no_github_links(path): assert not [b for b in BANNED if b in path.read_text()]
  def test_link_files_were_found(): assert len(FILES) >= 5
  def test_pyproject_points_to_gitlab():
      urls = tomllib.loads((REPO/"pyproject.toml").read_text())["project"]["urls"]
      assert urls["Source"] == "https://gitlab.uni-oldenburg.de/woto4860/rcol"
  ```
  (`tomllib` is 3.11+: use `pytest.importorskip("tomllib")` so 3.10 skips that one test.)
- [ ] **Step 2:** `uv run pytest tests/test_links.py -v` → FAIL on README, troubleshooting, index, pyproject.
- [ ] **Step 3:** Make the edits listed under **Files**. Badge: `[![pipeline](https://gitlab.uni-oldenburg.de/woto4860/rcol/badges/main/pipeline.svg)](https://gitlab.uni-oldenburg.de/woto4860/rcol/-/pipelines)`. "Tested on" → `Linux (CI); used on Windows and macOS`.
- [ ] **Step 4:** `uv run pytest` → all pass; `uv run mkdocs build --strict` → no warnings.
- [ ] **Step 5:** Commit `docs: point links at gitlab.uni-oldenburg.de`.

### Task 5: GitLab CI replaces GitHub Actions

**Files:**
- Create: `.gitlab-ci.yml`
- Create (only if Pages is **not** enabled per Task 2 Step 2): `.readthedocs.yaml`
- Delete: `.github/workflows/ci.yml`, `.github/workflows/deploy-docs.yml`, `.github/copilot-instructions.md`
- Modify: `tests/test_links.py`

- [ ] **Step 1: Write the failing test** in `tests/test_links.py`:
  ```python
  def test_github_workflows_are_gone(): assert not (REPO/".github").exists()
  def test_gitlab_ci_runs_the_python_matrix():
      ci = yaml.safe_load((REPO/".gitlab-ci.yml").read_text())
      assert ci["test"]["parallel"]["matrix"][0]["PY"] == ["3.10","3.11","3.12","3.13","3.14"]
      assert ci["test"]["image"] == "python:${PY}"
  ```
- [ ] **Step 2:** `uv run pytest tests/test_links.py -v` → the two new tests FAIL.
- [ ] **Step 3:** Write `.gitlab-ci.yml` with stages `test`, `docs`:
  - `test`: `image: python:${PY}`, the matrix above; `before_script: pip install uv`; script `uv sync`, `uv run pytest`, then the PyPI smoke test from the old `ci.yml` (`python -m pip install rcol` and the `from rcol.instruments import fal, ehi, bdi_ii, moca, tmt, wnss` check). Cache `.cache/uv` keyed on `pyproject.toml`.
  - If Pages enabled: job named `pages` (GitLab requires the name), `image: python:3.11`, `uv sync --group docs`, `uv run mkdocs build --strict --site-dir public`, `artifacts: paths: [public]`, `rules: - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH`. Set `mkdocs.yml` `site_url` to the URL shown in *Deploy → Pages*.
  - If Pages disabled: job `docs` running the same strict build on every push (no deploy), plus `.readthedocs.yaml` (v2, `build.os: ubuntu-24.04`, `python: "3.11"`, `mkdocs.configuration: mkdocs.yml`, install via pip `.` with the docs extras listed in `pyproject.toml`'s `docs` group). `site_url` → `https://rcol.readthedocs.io/`.
- [ ] **Step 4:** `git rm -r .github`; `uv run pytest` → all pass.
- [ ] **Step 5:** Commit `ci: move from GitHub Actions to GitLab CI`.

### Task 6: Switch origin to GitLab and see the pipeline pass

- [ ] **Step 1:** `git remote rename origin github && git remote rename gitlab origin`; `git branch -u origin/main`.
- [ ] **Step 2:** `git push origin main`.
- [ ] **Step 3 (Julius):** Open `https://gitlab.uni-oldenburg.de/woto4860/rcol/-/pipelines` and report the result. Expected: 5 `test` jobs and the docs job green. If jobs sit in *pending*, there are no runners: stop and decide with Julius (request uni runners, or register a project runner).
- [ ] **Step 4 (Julius, only if Read the Docs):** Import the public GitLab URL at readthedocs.org; first build green at `https://rcol.readthedocs.io/`.
- [ ] **Step 5:** README badge renders on the GitLab project page.

### Task 7: Retire GitHub

- [ ] **Step 1 (Julius):** Recreate issue #13 on GitLab with its original text and a line "Moved from github.com/JuliusWelzel/rcol#13".
- [ ] **Step 2:** On a branch off `github/main`, replace `README.md` with a short notice: the project moved to `https://gitlab.uni-oldenburg.de/woto4860/rcol`, this repo is archived, how to repoint a clone (`git remote set-url origin https://gitlab.uni-oldenburg.de/woto4860/rcol.git`). Show Julius the text; after his OK, push it to `github/main`. (This deliberately diverges GitHub from GitLab; the link test does not run there.)
- [ ] **Step 3:** After Julius confirms, `gh repo edit JuliusWelzel/rcol --homepage https://gitlab.uni-oldenburg.de/woto4860/rcol --description "Moved to gitlab.uni-oldenburg.de/woto4860/rcol"`, then `gh repo archive JuliusWelzel/rcol --yes`. Turn off GitHub Pages first (*Settings → Pages*) so the old docs site stops serving stale content.
- [ ] **Step 4:** `git remote remove github`; `git remote -v` shows only `gitlab.uni-oldenburg.de`.
- [ ] **Step 5:** Note for the next release: bump version so PyPI picks up `[project.urls]`.
