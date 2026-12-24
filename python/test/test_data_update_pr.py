"""#205 (ADR-026): .github/scripts/data_update_pr.sh, the step of the data-update job that opens the PR. Seam: the script on
a real clone of a local remote, with a fake `gh` that records its calls."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / ".github" / "scripts" / "data_update_pr.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None or (os.name == "nt" and "MSYSTEM" not in os.environ),
                                reason="needs bash (on Windows: run pytest from Git Bash)")
DATA = "web/public/data/month.json"
CONFIG = [f"python/analytics/{f}" for f in ("regulations.json", "regulation_flags.json", "regulation_rules/r.json")] + [
    "web/src/app/pages/method/regulation-rules.json"]
# `gh pr list` answers with the PR number in the file `open_pr`, if there is one
GH = """#!/usr/bin/env bash
echo "$*" >> "$GH_DIR/calls"
[ "$2" != list ] || cat "$GH_DIR/open_pr" 2>/dev/null || true
"""


class Repo:
    def __init__(self, tmp):
        self.tmp, self.remote, self.clone = tmp, tmp / "remote.git", tmp / "clone"
        (tmp / "gh").mkdir()
        (tmp / "gh" / "gh").write_text(GH, encoding="utf-8", newline="\n")
        (tmp / "gh" / "gh").chmod(0o755)
        self.git("init", "-q", "--bare", "-b", "main", str(self.remote), cwd=tmp)
        self.checkout()
        for path in (DATA, *CONFIG):
            self.write("old", path)
        self.git("add", ".")
        self.git("commit", "-qm", "start")
        self.git("push", "-q", "origin", "HEAD:main")

    def git(self, *args, cwd=None):
        ident = ["-c", "user.name=Owner", "-c", "user.email=owner@example.com", "-c", "core.autocrlf=false"]
        return subprocess.run(["git", *ident, *args], cwd=cwd or self.clone, check=True, capture_output=True,
                              text=True).stdout.strip()

    def checkout(self):
        """A new clone, as every run of the job has."""
        self.clone = self.tmp / f"clone{len(list(self.tmp.glob('clone*')))}"
        self.git("clone", "-q", str(self.remote), str(self.clone), cwd=self.tmp)

    def write(self, text, path=DATA):
        path = self.clone / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def job(self, data=None, path=DATA):
        """One run in a new clone: `data` = what refresh wrote to `path`, None = nothing new. Returns (exit code, `gh` changes)."""
        self.checkout()
        body = self.tmp / "body.md"
        body.unlink(missing_ok=True)
        if data:
            self.write(data, path)
            body.write_text("report", encoding="utf-8")
        calls = self.tmp / "gh" / "calls"
        calls.unlink(missing_ok=True)
        env = {**os.environ, "GH_DIR": (self.tmp / "gh").as_posix(),
               "PATH": f"{self.tmp / 'gh'}{os.pathsep}{os.environ['PATH']}"}
        code = subprocess.run([BASH, SCRIPT.as_posix(), body.as_posix()], cwd=self.clone, env=env).returncode
        lines = calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []
        return code, [re.sub(r" (--title|-F) .*|--silent --method ", "", c) for c in lines if not c.startswith("pr list")]

    def pr_is_open(self):
        (self.tmp / "gh" / "open_pr").write_text("7\n", encoding="utf-8")

    def heads(self):
        return dict(reversed(line.split()) for line in self.git("ls-remote", "--heads", "origin").splitlines())

    def proposed(self, path=DATA):
        return self.git("--git-dir", str(self.remote), "show", f"data-update:{path}")


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)


def test_new_data_opens_a_pr_and_leaves_main_alone(repo):
    main = repo.heads()["refs/heads/main"]
    assert repo.job("new") == (0, ["pr create --base main --head data-update"])
    assert repo.proposed() == "new" and repo.heads()["refs/heads/main"] == main


def test_nothing_new_opens_nothing(repo):
    assert repo.job() == (0, [])
    assert list(repo.heads()) == ["refs/heads/main"]


def test_a_second_run_while_the_pr_is_open_changes_nothing(repo):
    repo.job("new")
    repo.pr_is_open()
    before = repo.heads()
    assert repo.job("new") == (0, [])
    assert repo.heads() == before


def test_newer_data_updates_the_open_pr(repo):
    repo.job("new")
    repo.pr_is_open()
    assert repo.job("newer") == (0, ["api PATCH repos/{owner}/{repo}/pulls/7"])
    assert repo.proposed() == "newer"


@pytest.mark.parametrize("path", CONFIG)
def test_a_rule_flag_or_registry_change_alone_opens_and_updates_the_pr(repo, path):       # #210
    assert repo.job("new", path) == (0, ["pr create --base main --head data-update"])
    repo.pr_is_open()
    assert repo.job("newer", path) == (0, ["api PATCH repos/{owner}/{repo}/pulls/7"])
    assert repo.proposed(path) == "newer"


def test_a_branch_left_by_a_closed_pr_is_reused(repo):
    repo.job("new")
    assert repo.job("newer") == (0, ["pr create --base main --head data-update"])
    assert repo.proposed() == "newer"


def test_somebody_elses_commit_on_the_open_pr_is_not_overwritten(repo):
    repo.job("new")
    repo.pr_is_open()
    repo.checkout()
    repo.git("checkout", "-q", "data-update")
    repo.write("fixed by hand")
    repo.git("commit", "-qam", "fix")
    repo.git("push", "-q", "origin", "data-update")
    code, changes = repo.job("newer")
    assert code != 0 and changes == []
    assert repo.proposed() == "fixed by hand"


def test_a_merge_commit_by_somebody_else_is_not_overwritten(repo):
    repo.job("new")
    repo.pr_is_open()
    repo.checkout()
    (repo.clone / "other.txt").write_text("main moved", encoding="utf-8")
    repo.git("add", ".")
    repo.git("commit", "-qm", "other work")
    repo.git("push", "-q", "origin", "HEAD:main")
    repo.git("checkout", "-q", "data-update")
    repo.git("merge", "-q", "--no-ff", "-m", "update branch", "main")
    repo.git("push", "-q", "origin", "data-update")
    before = repo.heads()
    code, changes = repo.job("newer")
    assert code != 0 and changes == [] and repo.heads() == before
