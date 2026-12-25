# SPDX-License-Identifier: Apache-2.0

"""Bring changes of NVIDIA/auto-ontology into this Korean edition.

The whole procedure is in ``docs/upstream-sync.md``. Commands::

    python3 dev_tools/upstream_sync.py status   # how far behind, what will conflict
    python3 dev_tools/upstream_sync.py merge    # merge on a new branch, uncommitted
    python3 dev_tools/upstream_sync.py notes    # refresh the base commit and file lists
    python3 dev_tools/upstream_sync.py check    # the checks a merge tends to break

``status`` changes nothing but the ``upstream`` remote's refs. Nothing here
commits or pushes.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM_URL = "https://github.com/NVIDIA/auto-ontology.git"
UPSTREAM = "upstream/main"
CHANGES_DOC = "docs/korean-edition-changes.md"
README = "README.ko.md"
WORKFLOWS = ".github/workflows/"

# Upstream changes that text conflicts do not show but a person should read.
WATCHED = (
    ("Database migrations", ("alembic/versions/",)),
    ("Dependencies", ("pyproject.toml", "uv.lock", "frontend/package.json")),
    ("Workflows", (WORKFLOWS,)),
    ("Agent instructions", ("CLAUDE.md", "AGENTS.md", ".claude/", "skills/")),
    (
        "Prompts and the answering loop",
        (
            "auto_ontology/retrieval/text_to_sql/prompts.py",
            "auto_ontology/retrieval/text_to_sql/react/",
        ),
    ),
    ("Term and description generation", ("auto_ontology/semantic/",)),
)


class SyncError(Exception):
    """A state the command cannot go on from; the message says what to do."""


def git(*args: str, ok: tuple[int, ...] = (0,)) -> str:
    """Output of a git command in the repository."""
    done = subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if done.returncode not in ok:
        raise SyncError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout.strip()


def _lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line]


def fetch() -> None:
    if "upstream" not in _lines(git("remote")):
        git("remote", "add", "upstream", UPSTREAM_URL)
    # A shallow clone has no merge base to compare from.
    if git("rev-parse", "--is-shallow-repository") == "true":
        git("fetch", "--unshallow", "origin")
    git("fetch", "--no-tags", "upstream", "main")


def base(ours: str) -> str:
    return git("merge-base", ours, UPSTREAM)


def changed(start: str, end: str, status: str = "") -> list[str]:
    flags = ["--no-renames", "--name-only"]
    if status:
        flags.append(f"--diff-filter={status}")
    return _lines(git("diff", *flags, start, end))


def predicted_conflicts(ours: str) -> list[str]:
    """Files git could not merge by itself, without touching the checkout."""
    out = git(
        "merge-tree",
        "--write-tree",
        "--name-only",
        "--no-messages",
        ours,
        UPSTREAM,
        ok=(0, 1),
    )
    removed = set(changed(base(ours), ours, "D"))
    # The first line is the tree. ``merge`` settles files this edition removed.
    return [path for path in _lines(out)[1:] if path not in removed]


def status(ours: str) -> str:
    """A Markdown report of what a merge into *ours* would bring."""
    start = base(ours)
    behind = int(git("rev-list", "--count", f"{ours}..{UPSTREAM}"))
    head = git("log", "-1", "--format=%h (%cs)", UPSTREAM)
    lines = [f"Base `{start[:8]}`, upstream `{head}`: {behind} commit(s) behind."]
    if not behind:
        return lines[0]
    theirs = changed(start, UPSTREAM)
    both = sorted(set(theirs) & set(changed(start, ours)))
    conflicts = predicted_conflicts(ours)
    lines += ["", f"## Conflicts ({len(conflicts)})", ""]
    lines += [f"- `{path}`" for path in conflicts] or ["None."]
    clean = [path for path in both if path not in conflicts]
    lines += ["", f"## Changed on both sides, merged without a conflict ({len(clean)})"]
    lines += ["", *(f"- `{path}`" for path in clean)]
    for title, prefixes in WATCHED:
        if hits := [path for path in theirs if path.startswith(prefixes)]:
            lines += ["", f"## {title} ({len(hits)})", ""]
            lines += [f"- `{path}`" for path in hits]
    lines += ["", "## Commits", ""]
    lines += _lines(
        git("log", "--no-merges", "--format=- %h %s", f"{ours}..{UPSTREAM}")
    )
    return "\n".join(lines)


def merge(ours: str, branch: str | None) -> list[str]:
    """Merge upstream on a new branch without committing; the open conflicts."""
    if git("status", "--porcelain"):
        raise SyncError("the working tree has changes; commit or stash them first")
    if git("rev-list", "--count", f"{ours}..{UPSTREAM}") == "0":
        raise SyncError("nothing to merge")
    start = base(ours)
    removed = set(changed(start, ours, "D"))
    branch = branch or f"sync/upstream-{git('rev-parse', '--short=8', UPSTREAM)}"
    git("switch", "--no-track", "-c", branch, ours)
    # zdiff3 also shows the text both sides started from.
    git(
        "-c",
        "merge.conflictStyle=zdiff3",
        "merge",
        "--no-ff",
        "--no-commit",
        UPSTREAM,
        ok=(0, 1),
    )
    if not (ROOT / git("rev-parse", "--git-path", "MERGE_HEAD")).exists():
        raise SyncError("git did not start the merge; run it by hand to see why")
    unmerged = _lines(git("diff", "--name-only", "--diff-filter=U"))
    # Files this edition removed (NVIDIA's publishing workflows) stay removed.
    for path in [path for path in unmerged if path in removed]:
        git("rm", "-q", "--force", "--", path)
    return [path for path in unmerged if path not in removed]


def _merged_state() -> tuple[str, str]:
    """The upstream commit the checkout is based on, and the staged files' tree.

    While upstream is being merged the base is the commit being merged. Merging
    anything else, such as a newer ``origin/main``, leaves the base alone.
    """
    if git("diff", "--name-only", "--diff-filter=U"):
        raise SyncError("resolve the conflicts and `git add` them first")
    start = base("HEAD")
    path = ROOT / git("rev-parse", "--git-path", "MERGE_HEAD")
    if path.exists():
        merging = path.read_text().split()[0]
        if git("merge-base", merging, UPSTREAM) == merging:
            start = merging
    return start, git("write-tree")


def notes() -> list[str]:
    """Rewrite the base commit and the lists of staged files; what it changed."""
    upstream, tree = _merged_state()
    date = git("log", "-1", "--format=%cs", upstream)
    short = upstream[:8]
    lists = {
        "Modified": changed(upstream, tree, "MT"),
        "Removed": changed(upstream, tree, "D"),
        "Added": sorted({*changed(upstream, tree, "A"), CHANGES_DOC}),
    }
    if new := [path for path in lists["Removed"] if not path.startswith(WORKFLOWS)]:
        print(f"note: removed here but not a workflow: {', '.join(new)}")
    body = [
        "<!--",
        "SPDX-License-Identifier: Apache-2.0",
        "-->",
        "",
        "# Files changed in the Korean edition",
        "",
        f"Base: NVIDIA/auto-ontology `{short}` ({date}). As section 4(b) of the Apache",
        "License 2.0 asks, these are the files this edition modified or added.",
        "`dev_tools/upstream_sync.py notes` writes this file.",
    ]
    for title, paths in lists.items():
        body += ["", f"## {title}", ""]
        if title == "Removed":
            body += ["Workflows that publish NVIDIA images, charts and docs.", ""]
        body += [f"- `{path}`" for path in paths]
    written = []
    if _write(CHANGES_DOC, "\n".join(body) + "\n"):
        written.append(CHANGES_DOC)
    readme = (ROOT / README).read_text(encoding="utf-8")
    line = re.compile(
        r"(`NVIDIA/auto-ontology`의 )`[0-9a-f]{7,40}` \(\d{4}-\d\d-\d\d\)"
    )
    updated, count = line.subn(rf"\g<1>`{short}` ({date})", readme)
    if count != 1:
        raise SyncError(f"{README}: expected one base commit line, found {count}")
    if _write(README, updated):
        written.append(README)
    return written


def _write(path: str, text: str) -> bool:
    target = ROOT / path
    if target.exists() and target.read_text(encoding="utf-8") == text:
        return False
    target.write_text(text, encoding="utf-8")
    return True


def conflict_markers() -> list[str]:
    """Tracked files with a conflict marker left in."""
    out = git("grep", "-lE", r"^(<{7} |>{7} |\|{7} )", ok=(0, 1))
    return _lines(out)


PYTHON_DIRS = ["auto_ontology", "alembic", "dev_tools"]
CHECKS: tuple[tuple[str, str, list[str]], ...] = (
    ("Ruff lint", ".", ["uv", "run", "ruff", "check", *PYTHON_DIRS]),
    ("Ruff format", ".", ["uv", "run", "ruff", "format", "--check", *PYTHON_DIRS]),
    ("Translations", "frontend", ["pnpm", "i18n:check", "--unused", "--types"]),
    ("Frontend format", "frontend", ["pnpm", "format:check"]),
    ("Frontend lint", "frontend", ["pnpm", "lint"]),
)
SPECS = ("docs/openapi", "mcp/auto_ontology_mcp/auto-ontology-api.json")


def _run(folder: str, command: list[str]) -> tuple[bool, str]:
    """Whether *command* succeeded, and the end of what it printed."""
    done = subprocess.run(command, cwd=ROOT / folder, capture_output=True, text=True)
    output = "\n".join((done.stdout + done.stderr).splitlines()[-40:])
    return done.returncode == 0, output


def check() -> list[str]:
    """Run every check, print the output of those that fail, return their names."""
    failed = []

    def report(name: str, ok: bool, output: str) -> None:
        print(f"{'ok  ' if ok else 'FAIL'}  {name}", flush=True)
        if not ok:
            failed.append(name)
            print(output)

    markers = conflict_markers()
    report("Conflict markers", not markers, "\n".join(markers))
    # The environments first: the checks below share them and run side by side.
    ran, output = _run(".", ["uv", "run", "alembic", "heads"])
    # Two heads: both sides added a migration on the same parent.
    report("One migration head", ran and output.count("(head)") == 1, output)
    report(
        "Frontend packages", *_run("frontend", ["pnpm", "install", "--frozen-lockfile"])
    )
    # In this order: the web app's spec is made from the backend's.
    generate = ["uv", "run", "python", "-m", "dev_tools.generate_backend_openapi"]
    report("Backend OpenAPI", *_run(".", generate))
    report("Web app OpenAPI", *_run("frontend", ["pnpm", "openapi"]))
    with ThreadPoolExecutor(4) as pool:
        jobs = [(name, pool.submit(_run, folder, cmd)) for name, folder, cmd in CHECKS]
        for name, job in jobs:
            report(name, *job.result())
    stale = git("diff", "--name-only", "--", *SPECS)
    report("Committed API specs", not stale, f"regenerated, commit:\n{stale}")
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "merge"):
        command = commands.add_parser(name)
        command.add_argument("--ours", default="origin/main", help="our branch")
        if name == "merge":
            command.add_argument("--branch", help="default: sync/upstream-<commit>")
    commands.add_parser("notes")
    commands.add_parser("check")
    args = parser.parse_args()
    try:
        if args.command in ("status", "merge"):
            fetch()
            git("fetch", "origin", "main")
        if args.command == "status":
            print(status(args.ours))
        elif args.command == "merge":
            conflicts = merge(args.ours, args.branch)
            print(f"on {git('branch', '--show-current')}, not committed yet")
            for path in conflicts:
                print(f"conflict: {path}")
            return 2 if conflicts else 0
        elif args.command == "notes":
            print("\n".join(notes()) or "already up to date")
        elif failed := check():
            print(f"\n{len(failed)} failed: {', '.join(failed)}")
            return 1
    except SyncError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
