# SPDX-License-Identifier: Apache-2.0

"""Ask two versions of the code the same questions and compare the answers.

Used after merging upstream (``docs/upstream-sync.md``)::

    # Korean: our main against the merge
    python3 -I dev_tools/korean_eval/compare_versions.py origin/main HEAD
    # English: NVIDIA's original against the merge
    python3 -I dev_tools/korean_eval/compare_versions.py upstream/main HEAD \\
        --lang en --questions my_questions.json

Each version gets its own checkout, its own store and its own server; the
models and the questions are the same. The settings come from the environment,
or from ``.env``: ``POSTGRES_*`` (a role that may create databases; the
question databases are on the same server), ``DEFAULT_MODELS_*`` or
``REASONING_*``, ``EMBED_*``. ``AUTH_SECRET`` is made up when unset.

``--questions`` is a JSON list of ``{"id", "db", "question", "gold_sql"}``, with
``"en"`` for the English wording and ``"order_matters"`` where it applies.
Without it, the 50 Korean questions over ``korean_smb`` are asked. They were
used while this edition was developed, so they can show a regression and never
an improvement.

Everything is kept in ``--work``. Run the command again to go on where it
stopped, with ``--runs 3`` to add a third pass. Stores are named
``cmp_<hash>`` and are left for you to drop.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run_eval = _load("run_eval")


def read_env_file(path: Path) -> dict[str, str]:
    """``KEY=value`` lines of an env file, quotes removed."""
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        key = key.removeprefix("export ").strip()
        if not sep or not key.replace("_", "").isalnum():
            continue
        value = value.strip()
        if value[:1] in ("'", '"') and (end := value.find(value[0], 1)) > 0:
            values[key] = value[1:end]
        else:
            # An unquoted value ends where a comment starts.
            values[key] = re.split(r"(?:^|\s)#", value, maxsplit=1)[0].strip()
    return values


def sign_test(gained: int, lost: int) -> float:
    """Two-sided exact p-value of *gained* against *lost* changed answers."""
    changed = gained + lost
    if not changed:
        return 1.0
    tail = sum(math.comb(changed, k) for k in range(min(gained, lost) + 1))
    return min(1.0, 2 * tail / 2**changed)


def compare(before: list[dict[str, bool]], after: list[dict[str, bool]]) -> dict:
    """Totals per run, and the questions whose number of right runs changed.

    Only questions scored in every run count, so a failed run cannot pass as a
    difference between the versions.
    """
    runs = before + after
    common = sorted(set.intersection(*(set(run) for run in runs))) if runs else []

    def share(side: list[dict[str, bool]], question: str) -> float:
        return sum(run[question] for run in side) / len(side)

    change = {q: share(after, q) - share(before, q) for q in common}
    gained = sorted(q for q, delta in change.items() if delta > 0)
    lost = sorted(q for q, delta in change.items() if delta < 0)
    return {
        "questions": len(common),
        "before": [sum(run[q] for q in common) for run in before],
        "after": [sum(run[q] for q in common) for run in after],
        "difference_pp": 100 * sum(change.values()) / len(common) if common else 0.0,
        "gained": gained,
        "lost": lost,
        "p": sign_test(len(gained), len(lost)),
    }


# Settings that change what is compiled or answered.
SETTINGS = (
    "AUTO_ONTOLOGY_",
    "DEFAULT_MODELS_",
    "EMBED_",
    "LLM_",
    "NON_REASONING_",
    "REASONING_",
    "RERANK_",
    "SEMANTIC_",
    "TEXT_TO_SQL_",
)


def model_settings(env: dict[str, str]) -> dict[str, str]:
    return {
        key: value
        for key, value in sorted(env.items())
        if key.startswith(SETTINGS) and not key.endswith(("_KEY", "PASSWORD", "EMAIL"))
    }


def digest(value: object) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


class Version:
    """One checkout with its own store and server."""

    def __init__(self, ref: str, lang: str, work: Path, env: dict[str, str]) -> None:
        self.ref = ref
        self.sha = _git("rev-parse", f"{ref}^{{commit}}")
        # The store holds what this commit compiled with these settings, so
        # other ones must not reuse it.
        server = [env["POSTGRES_HOST"], env["POSTGRES_PORT"]]
        self.key = digest([self.sha, lang, server, model_settings(env)])
        self.store = f"cmp_{self.key}"
        self.dir = work / self.key
        self.tree = work / f"tree_{self.sha[:12]}"
        self.env = {
            **env,
            "POSTGRES_DATABASE": self.store,
            "AUTO_ONTOLOGY_LANGUAGE": lang,
            "PYTHONPATH": str(self.tree),
        }
        self.server: subprocess.Popen | None = None
        self.url = ""

    @property
    def python(self) -> str:
        return str(self.tree / ".venv/bin/python")

    def run(self, log: str, *cmd: str, **env: str) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / f"{log}.log"
        with path.open("w") as out:
            code = subprocess.run(
                cmd,
                cwd=self.tree,
                env={**self.env, **env},
                stdout=out,
                stderr=subprocess.STDOUT,
            ).returncode
        if code:
            sys.exit(f"{self.ref}: {log} failed, see {path}")

    def prepare(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        if not self.tree.exists():
            # Forget checkouts whose folder was deleted by hand.
            _git("worktree", "prune")
            _git("worktree", "add", "--detach", str(self.tree), self.sha)
        self.run("sync", "uv", "sync", "--extra", "kumo")
        ready = self.dir / "store_ready"
        # The stores are dropped by hand, which leaves these marks behind.
        if ready.exists() and self._store_exists():
            return
        for mark in (ready, *self.dir.glob("*.built")):
            mark.unlink(missing_ok=True)
        admin = ["psql", "-q", "-v", "ON_ERROR_STOP=1", "-d", "postgres", "-c"]
        self.run("drop", *admin, f'DROP DATABASE IF EXISTS "{self.store}"')
        self.run("create", *admin, f'CREATE DATABASE "{self.store}"')
        # Before the builds, which would race each other to create it.
        extension = "CREATE EXTENSION IF NOT EXISTS vector"
        self.run("extension", "psql", "-q", "-d", self.store, "-c", extension)
        self.run("migrate", self.python, "-m", "alembic", "upgrade", "head")
        tables = str(HERE / "frontend_tables.sql")
        self.run("tables", "psql", "-q", "-d", self.store, "-f", tables)
        ready.touch()

    def _store_exists(self) -> bool:
        query = f"SELECT 1 FROM pg_database WHERE datname = '{self.store}'"
        rows, error = run_eval.run_sql(query, "psql -d postgres", read_only=True)
        if rows is None:
            sys.exit(f"cannot reach Postgres: {error}")
        return bool(rows)

    def build(self, database: str) -> None:
        """Ingest and compile *database* once."""
        done = self.dir / f"{database}.built"
        if done.exists():
            return
        started = time.monotonic()
        source = _source_url(self.env, database)
        for step in (["ingest", "--reset"], ["compile"]):
            self.run(
                f"{database}.{step[0]}",
                self.python,
                str(HERE / "pipeline.py"),
                *step,
                CONNECTION_STRINGS=source,
            )
        done.touch()
        print(f"  {self.ref} {database}: {time.monotonic() - started:.0f}s", flush=True)

    def start(self, port: int, databases: list[str]) -> None:
        self.url = f"http://127.0.0.1:{port}"
        if _answers(self.url):
            sys.exit(f"port {port} is already in use; choose others with --port")
        app = "auto_ontology.server.__main__:create_app"
        with (self.dir / "server.log").open("w") as log:
            self.server = subprocess.Popen(
                [self.python, "-m", "uvicorn", app, "--factory", "--port", str(port)],
                cwd=self.tree,
                # The server only answers about databases it has a connection to.
                env={
                    **self.env,
                    "CONNECTION_STRINGS": ",".join(
                        _source_url(self.env, database) for database in databases
                    ),
                },
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        for _ in range(120):
            if self.server.poll() is not None:
                break
            if _answers(self.url):
                return
            time.sleep(1)
        self.stop()
        sys.exit(f"{self.ref}: the server did not start, see {self.dir / 'server.log'}")

    def stop(self) -> None:
        if self.server is not None:
            self.server.terminate()
            try:
                self.server.wait(30)
            except subprocess.TimeoutExpired:
                self.server.kill()


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout.strip()


def warn_about_one_sided_settings(versions: list[Version], env: dict[str, str]) -> None:
    """Name the settings in force that only one version's code reads.

    Such a setting is part of the difference being measured.
    """
    for key in model_settings(env):
        if not env[key] or key == "AUTO_ONTOLOGY_LANGUAGE":
            continue
        reads = [
            subprocess.run(
                ["git", "grep", "-q", key, version.sha, "--", "auto_ontology"], cwd=ROOT
            ).returncode
            == 0
            for version in versions
        ]
        if reads[0] != reads[1]:
            only = versions[reads.index(True)].ref
            print(f"warning: only {only} reads {key}; unset it to compare the code")


def _source_url(env: dict[str, str], database: str) -> str:
    user, password = (
        urllib.parse.quote(env[key], safe="")
        for key in ("POSTGRES_USER", "POSTGRES_PASSWORD")
    )
    return (
        f"postgresql://{user}:{password}"
        f"@{env['POSTGRES_HOST']}:{env['POSTGRES_PORT']}/{database}"
    )


def _answers(url: str) -> bool:
    try:
        urllib.request.urlopen(f"{url}/api/health", timeout=5).close()
    except urllib.error.HTTPError:
        return True
    except OSError:
        return False
    return True


def ask(version: Version, questions: list[dict], run: int, args) -> dict[str, bool]:
    """Ask every question once; right or wrong per id, unscored ones left out."""
    path = version.dir / f"{args.set_name}.{run}.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    os.environ["AUTO_ONTOLOGY_URL"] = version.url

    def one(q: dict) -> tuple[str, dict]:
        text = q["en"] if args.lang == "en" and "en" in q else q["question"]
        try:
            answer = run_eval.ask_one(text, q["db"])
        except (OSError, http.client.HTTPException) as exc:
            answer = {"sql_code": None, "response": None, "error": repr(exc)}
        answer["ok"] = _score(q, answer, f"psql -d {q['db']}")
        return q["id"], answer

    todo = [q for q in questions if saved.get(q["id"], {}).get("ok") is None]
    with ThreadPoolExecutor(args.jobs) as pool:
        for question_id, answer in pool.map(one, todo):
            saved[question_id] = answer
            path.write_text(
                json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8"
            )
    asked = [saved[q["id"]] for q in questions]
    right = sum(bool(a["ok"]) for a in asked)
    failed = sum(a["ok"] is None for a in asked)
    note = f", {failed} not scored" if failed else ""
    print(f"  {version.ref} run {run}: {right}/{len(asked)}{note}", flush=True)
    return {q["id"]: a["ok"] for q, a in zip(questions, asked) if a["ok"] is not None}


def _score(q: dict, answer: dict, psql: str) -> bool | None:
    """``None`` when no answer came back or the gold SQL does not run."""
    if answer["error"] or not (answer["sql_code"] or answer["response"]):
        return None
    gold, _ = run_eval.run_sql(q["gold_sql"], psql, read_only=True)
    if gold is None:
        return None
    if not answer["sql_code"]:
        return False
    rows, _ = run_eval.run_sql(answer["sql_code"], psql, read_only=True)
    return rows is not None and run_eval._matches_any(q, gold, rows, psql)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("before", help="git ref to compare with")
    parser.add_argument("after", help="git ref of the change")
    parser.add_argument("--lang", choices=["ko", "en"], default="ko")
    parser.add_argument("--questions", type=Path, help="JSON file of questions")
    parser.add_argument("--db", nargs="*", help="only the questions of these databases")
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--jobs", type=int, default=4, help="questions asked at once")
    parser.add_argument("--builds", type=int, default=3, help="databases built at once")
    parser.add_argument("--port", type=int, default=3011, help="this one and the next")
    parser.add_argument("--work", type=Path, default=HERE / "build" / "compare")
    args = parser.parse_args()

    env = {**read_env_file(ROOT / ".env"), **os.environ}
    for key, default in (("POSTGRES_HOST", "localhost"), ("POSTGRES_PORT", "5432")):
        env.setdefault(key, default)
    if missing := [k for k in ("POSTGRES_USER", "POSTGRES_PASSWORD") if not env.get(k)]:
        sys.exit(f"not set: {', '.join(missing)}")
    env.setdefault("AUTH_SECRET", hashlib.sha256(os.urandom(32)).hexdigest())
    pg = {
        "PGHOST": env["POSTGRES_HOST"],
        "PGPORT": env["POSTGRES_PORT"],
        "PGUSER": env["POSTGRES_USER"],
        "PGPASSWORD": env["POSTGRES_PASSWORD"],
    }
    env.update(pg)
    # The servers are on this machine; a proxy would answer in their place.
    for key in ("NO_PROXY", "no_proxy"):
        local = ["127.0.0.1", "localhost", os.environ.get(key, "")]
        os.environ[key] = env[key] = ",".join(filter(None, local))
    # run_eval reads these from its own environment.
    os.environ.update(pg, AUTH_SECRET=env["AUTH_SECRET"])
    os.environ.pop("AUTO_ONTOLOGY_API_TOKEN", None)

    if args.questions:
        questions = json.loads(args.questions.read_text(encoding="utf-8"))
        args.set_name = args.questions.stem
    elif args.lang == "en":
        sys.exit("the built-in questions are Korean; give --questions for English")
    else:
        questions = [{**q, "db": "korean_smb"} for q in run_eval.QUESTIONS]
        args.set_name = "korean_smb"
    if args.db:
        questions = [q for q in questions if q["db"] in args.db]
    if not questions:
        sys.exit("no questions")
    if len({q["id"] for q in questions}) < len(questions):
        sys.exit("two questions share an id")
    # Edited questions are asked again instead of reusing the old answers.
    args.set_name += "." + digest([args.lang, questions])

    work = args.work.resolve()
    versions = [Version(ref, args.lang, work, env) for ref in (args.before, args.after)]
    if versions[0].sha == versions[1].sha:
        sys.exit("both refs are the same commit")
    warn_about_one_sided_settings(versions, env)
    for version in versions:
        version.prepare()
    print("Building", flush=True)
    databases = list(dict.fromkeys(q["db"] for q in questions))
    with ThreadPoolExecutor(args.builds) as pool:
        # The first build of a store creates its vector tables, so it runs alone.
        for part in (databases[:1], databases[1:]):
            jobs = [pool.submit(v.build, db) for db in part for v in versions]
            for job in jobs:
                job.result()

    print("Asking", flush=True)
    results: list[list[dict[str, bool]]] = [[], []]
    try:
        for offset, version in enumerate(versions):
            version.start(args.port + offset, databases)
        # Alternate, so a slow or failing hour of the model hits both alike.
        for run in range(1, args.runs + 1):
            for side, version in zip(results, versions):
                side.append(ask(version, questions, run, args))
    finally:
        for version in versions:
            version.stop()

    result = compare(*results)
    result.update(lang=args.lang, before_ref=versions[0].sha, after_ref=versions[1].sha)
    out = work / f"{args.set_name}.{versions[0].key}-{versions[1].key}.json"
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(
        f"\n{result['questions']} questions, {args.lang}\n"
        f"  {args.before}: {result['before']}\n  {args.after}: {result['after']}\n"
        f"  difference {result['difference_pp']:+.1f} pp, p={result['p']:.2f}\n"
        f"  more often right: {' '.join(result['gained']) or '-'}\n"
        f"  less often right: {' '.join(result['lost']) or '-'}\n{out}"
    )
    if result["questions"] < len(questions):
        print(f"{len(questions) - result['questions']} question(s) were not scored")


if __name__ == "__main__":
    if not shutil.which("psql"):
        sys.exit("psql is not installed")
    main()
