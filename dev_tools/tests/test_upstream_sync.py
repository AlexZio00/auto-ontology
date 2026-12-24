# SPDX-License-Identifier: Apache-2.0

"""``upstream_sync`` against small repositories that stand in for the real two."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from dev_tools import upstream_sync as sync

WORKFLOW = ".github/workflows/release.yml"


def _git(folder: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=folder, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(folder: Path, message: str, files: dict[str, str | None]) -> str:
    for name, text in files.items():
        path = folder / name
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(folder, "add", "-A")
    _git(folder, "commit", "-qm", message)
    return _git(folder, "rev-parse", "HEAD")


@pytest.fixture
def repos(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """The upstream repository, and ours: forked, changed and one commit behind."""
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "t")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "t@example.com")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    upstream, ours = tmp_path / "up", tmp_path / "ours"
    upstream.mkdir()
    _git(upstream, "init", "-qb", "main")
    first = _commit(
        upstream,
        "first",
        {"shared.py": "a\nb\nc\n", "quiet.py": "1\n", WORKFLOW: "publish\n"},
    )
    _git(tmp_path, "clone", "-q", str(upstream), str(ours))
    _git(ours, "remote", "rename", "origin", "upstream")
    readme = f"- 기준: `NVIDIA/auto-ontology`의 `{first[:8]}` (2020-01-01)\n"
    _commit(
        ours,
        "edition",
        {
            "shared.py": "a\nours\nc\n",
            "korean.py": "ko\n",
            sync.README: readme,
            sync.CHANGES_DOC: "old\n",
            WORKFLOW: None,
        },
    )
    _commit(
        upstream,
        "second",
        {
            "shared.py": "a\ntheirs\nc\n",
            "quiet.py": "2\n",
            "alembic/versions/x.py": "\n",
            WORKFLOW: "publish more\n",
        },
    )
    _git(ours, "fetch", "-q", "upstream")
    monkeypatch.setattr(sync, "ROOT", ours)
    return upstream, ours


def test_status_names_what_needs_a_person(repos: tuple[Path, Path]) -> None:
    report = sync.status("main")

    assert "1 commit(s) behind" in report
    assert "## Conflicts (1)\n\n- `shared.py`" in report
    assert "## Database migrations (1)" in report
    # Reported as a changed workflow, not as a conflict: this edition removed it.
    assert f"## Workflows (1)\n\n- `{WORKFLOW}`" in report
    assert _git(repos[1], "status", "--porcelain") == ""


def test_merge_leaves_only_real_conflicts(repos: tuple[Path, Path]) -> None:
    ours = repos[1]

    assert sync.merge("main", "sync") == ["shared.py"]

    assert _git(ours, "branch", "--show-current") == "sync"
    assert (ours / "quiet.py").read_text() == "2\n"
    assert not (ours / WORKFLOW).exists()
    # Both sides and their common start.
    text = (ours / "shared.py").read_text()
    assert "ours" in text and "theirs" in text and "|||||||" in text
    with pytest.raises(sync.SyncError, match="resolve the conflicts"):
        sync.notes()


def test_notes_describe_the_merge_before_it_is_committed(
    repos: tuple[Path, Path],
) -> None:
    upstream, ours = repos
    sync.merge("main", "sync")
    (ours / "shared.py").write_text("a\nboth\nc\n")
    _git(ours, "add", "-A")

    assert set(sync.notes()) == {sync.CHANGES_DOC, sync.README}

    head = _git(upstream, "rev-parse", "--short=8", "HEAD")
    assert f"`{head}`" in (ours / sync.README).read_text(encoding="utf-8")
    doc = (ours / sync.CHANGES_DOC).read_text(encoding="utf-8")
    assert "## Modified\n\n- `shared.py`\n\n" in doc
    assert f"docs.\n\n- `{WORKFLOW}`\n" in doc
    assert "- `korean.py`" in doc and "quiet.py" not in doc

    # The same lists once it is committed.
    _git(ours, "add", "-A")
    _git(ours, "commit", "-qm", "merge")
    assert sync.notes() == []


def test_merging_our_own_branch_keeps_the_upstream_base(
    repos: tuple[Path, Path],
) -> None:
    ours = repos[1]
    first = _git(ours, "merge-base", "main", "upstream/main")
    _git(ours, "switch", "-qc", "other")
    _commit(ours, "other", {"other.py": "1\n"})
    _git(ours, "switch", "-q", "main")
    _git(ours, "merge", "-q", "--no-ff", "--no-commit", "other")

    sync.notes()

    assert f"`{first[:8]}`" in (ours / sync.README).read_text(encoding="utf-8")


def test_merge_refuses_a_dirty_tree_and_an_empty_merge(
    repos: tuple[Path, Path],
) -> None:
    ours = repos[1]
    (ours / "korean.py").write_text("edited\n")
    with pytest.raises(sync.SyncError, match="commit or stash"):
        sync.merge("main", None)
    _git(ours, "checkout", "-q", "korean.py")
    with pytest.raises(sync.SyncError, match="nothing to merge"):
        sync.merge("upstream/main", None)


def test_conflict_markers_are_found(repos: tuple[Path, Path]) -> None:
    ours = repos[1]
    assert sync.conflict_markers() == []
    _commit(ours, "left in", {"korean.py": "<<<<<<< HEAD\nx\n=======\ny\n"})
    assert sync.conflict_markers() == ["korean.py"]
