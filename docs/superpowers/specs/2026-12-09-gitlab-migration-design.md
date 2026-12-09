# Move rcol from GitHub to the Oldenburg GitLab

## Intent

Move rcol completely to the University of Oldenburg's GitLab (`gitlab.uni-oldenburg.de`), so that GitLab
is the only place it is developed. GitHub is retired once the move is done.

## Goals

- Copy the code and the full commit history (97 commits, one branch: `main`) to
  `gitlab.uni-oldenburg.de/woto4860/rcol` (personal space; woto4860 to be confirmed).
- Run the tests in GitLab CI.
- Publish the docs from GitLab.
- Point every URL (README, docs, PyPI homepage, badge) to GitLab.
- Leave GitHub as an archived, read-only repo that says where the project went.

## Non-goals

- Copying closed issues, merged PRs or the wiki. The one open issue (#13, REDCap
  multi-language tool) gets recreated by hand.
- Changing the package, its name on PyPI or how it is released.

## Anti-goals

- Losing the four files that are not committed yet (`CHANGELOG.md`, `src/rcol/_check.py`,
  `src/rcol/rtg.py`, `tests/test_check.py`).
- Deleting the GitHub repo: two forks and the old links would break with no notice.

## Approaches

| Approach | Copies | Tradeoff |
|---|---|---|
| GitLab's GitHub importer | code, history, issues, PRs, wiki | needs a GitHub token typed into GitLab |
| **Plain git push (chosen)** | code and history | issues stay on GitHub; #13 recreated by hand |
| Mirror during a transition | code, kept in sync | pointless for a full move |

Chosen by Julius: plain git push.

## Steps

1. **Commit the uncommitted work** on `main` and push it to GitHub, so both copies start equal.
2. **Create the GitLab project** (Julius, in the browser): blank project, no README, empty, at
   `gitlab.uni-oldenburg.de/woto4860/rcol`, visibility Public (GitHub repo is public).
3. **Set up access**: an SSH key for `gitlab.uni-oldenburg.de` added to the GitLab account, or HTTPS with a
   personal access token kept in the macOS keychain. Julius creates the key or token.
4. **Push**: add `gitlab` as a remote, push `main`, check the commit count matches (97+).
5. **Port CI** to `.gitlab-ci.yml`:
   - test job: `python:3.10` … `python:3.14` images, `uv sync`, `pytest`, the PyPI install smoke test
   - docs job: `mkdocs build --strict`
   - delete `.github/workflows/` and `.github/copilot-instructions.md`
6. **Rewrite URLs**: README badge and clone URL, the two `github.com/your-org/rcol` placeholders
   in `docs/setup/`, `mkdocs.yml` `site_url` and `repo_url`, and a `[project.urls]` block in
   `pyproject.toml` so the next PyPI release points to GitLab.
7. **Switch remotes**: `origin` → GitLab; keep GitHub only until step 8.
8. **Retire GitHub** (Julius): README notice "moved to gitlab.uni-oldenburg.de/…", then Settings → Archive.

## Open questions (need Julius)

- ~~GitLab username~~ — answered: `woto4860`.
- **Is GitLab Pages enabled** on gitlab.uni-oldenburg.de? No Pages domain answers in DNS, so probably not.
  Check: in the new project, is there a *Deploy → Pages* menu? If not, the docs go to
  **Read the Docs** (free, builds from any public git URL) instead.
- **Are there CI runners?** Check *Settings → CI/CD → Runners* in the new project. Shared runners
  at the uni are almost certainly Linux-only, so the test matrix drops Windows and macOS.

## Left to the builder

- Exact CI file layout, caching and image tags.
- The wording of the GitHub "moved" notice.
