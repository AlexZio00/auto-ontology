# SPDX-License-Identifier: Apache-2.0

"""The fork server forked from the API server, before it starts serving."""

import json
import os
import subprocess
import sys
import threading
import time
from multiprocessing import forkserver, resource_tracker, util
from pathlib import Path

import pytest
from pytest import MonkeyPatch

from auto_ontology.server.chat import worker as worker_module
from auto_ontology.server.chat import worker_fork_server

pytestmark = pytest.mark.skipif(
    sys.platform != "linux", reason="workers are forked on Linux only"
)

# What the API server does, in a process of its own: fork early, start a
# worker, lose the fork server, start another worker, exit.
_SERVER = """
import json, os, signal, sys
from multiprocessing import forkserver

AGENT = "auto_ontology.retrieval.text_to_sql.pipeline"

def report(out_q):
    from multiprocessing import resource_tracker
    parent = os.getppid()
    out_q.put({
        "parent": parent,
        "agent": AGENT in sys.modules,
        "parent_fds": sorted(
            os.readlink(f"/proc/{parent}/fd/{fd}").split(":")[0]
            for fd in os.listdir(f"/proc/{parent}/fd") if int(fd) > 2
        ),
        "command": open(f"/proc/{parent}/cmdline").read(),
        "tracker_pid": resource_tracker._resource_tracker._pid,
    })

def start_worker():
    context = worker._context()
    out_q = context.Queue()
    process = context.Process(target=report, args=(out_q,), daemon=True)
    process.start()
    found = out_q.get(timeout=120)
    process.join(timeout=10)
    return found

if __name__ == "__main__":
    from auto_ontology.server.chat import worker
    from auto_ontology.server.chat.worker_fork_server import fork_early

    leaked = open(__file__)
    forked = fork_early()
    pid = forkserver._forkserver._forkserver_pid
    first = start_worker()
    os.kill(pid, signal.SIGKILL)
    os.waitid(os.P_PID, pid, os.WEXITED | os.WNOWAIT)
    second = start_worker()
    print(json.dumps({"forked": forked, "pid": pid, "server": os.getpid(),
        "first": first, "second": second,
        "last": forkserver._forkserver._forkserver_pid}), flush=True)
"""


def _gone(pid: int) -> bool:
    for _ in range(100):
        if not os.path.exists(f"/proc/{pid}"):
            return True
        time.sleep(0.1)
    return False


@pytest.fixture
def script(tmp_path: Path) -> Path:
    path = tmp_path / "server.py"
    path.write_text(_SERVER)
    return path


def _environment() -> dict[str, str]:
    root = str(Path(__file__).resolve().parents[4])
    kept = {k: v for k, v in os.environ.items() if k != "CHAT_WORKER_START"}
    return {**kept, "PYTHONPATH": root}


def test_workers_come_from_the_forked_server_and_then_from_a_new_one(
    script: Path,
) -> None:
    done = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        timeout=300,
        env=_environment(),
    )
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout.splitlines()[-1])
    first, second = found["first"], found["second"]

    assert found["forked"]
    assert first["parent"] == found["pid"]
    assert first["agent"]
    # A fork, not a new program: it still has the command line of its parent.
    assert "server.py" in first["command"]
    # Nothing of the API server's: the listening socket, the "alive" pipe, the
    # signal pipe, the selector, and for the worker being started its pipe.
    assert first["parent_fds"].count("socket") == 1
    assert not [name for name in first["parent_fds"] if "server.py" in name]
    assert first["tracker_pid"] is None

    # The forked one was killed: the next worker is not lost with it.
    assert second["parent"] == found["last"] != found["pid"]
    assert second["agent"]
    assert "forkserver" in second["command"]

    assert _gone(found["last"])


@pytest.mark.parametrize("how", ["exit", "kill"])
def test_the_forked_server_ends_with_the_api_server(tmp_path: Path, how: str) -> None:
    path = tmp_path / "server.py"
    # Not the agent: only the fork and its end are looked at here.
    path.write_text(
        "import sys, types\n"
        "name = 'auto_ontology.server.chat.worker_preload'\n"
        "sys.modules[name] = types.ModuleType(name)\n"
        "import auto_ontology.server.chat as chat\n"
        "chat.worker_preload = sys.modules[name]\n"
        "from multiprocessing import forkserver\n"
        "from auto_ontology.server.chat.worker_fork_server import fork_early\n"
        "assert fork_early()\n"
        "print(forkserver._forkserver._forkserver_pid, flush=True)\n"
        "sys.stdin.read()\n"
    )
    server = subprocess.Popen(
        [sys.executable, str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        env=_environment(),
    )
    assert server.stdin is not None and server.stdout is not None
    pid = int(server.stdout.readline())
    assert os.path.exists(f"/proc/{pid}")
    if how == "kill":
        server.kill()
    server.stdin.close()
    server.wait(timeout=30)
    assert _gone(pid)


def test_nothing_is_loaded_or_forked_where_workers_are_spawned(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("CHAT_WORKER_START", "spawn")
    monkeypatch.setattr(forkserver, "ensure_running", lambda: pytest.fail("started"))
    assert not worker_fork_server.fork_early()


def _pretend_loaded(monkeypatch: MonkeyPatch) -> None:
    import types

    import auto_ontology.server.chat as chat

    name = f"{chat.__name__}.worker_preload"
    module = types.ModuleType(name)
    monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(chat, "worker_preload", module, raising=False)
    monkeypatch.delenv("CHAT_WORKER_START", raising=False)
    worker_module._start_method.cache_clear()


def test_a_process_with_threads_is_not_forked(monkeypatch: MonkeyPatch) -> None:
    _pretend_loaded(monkeypatch)
    monkeypatch.setattr(forkserver, "ensure_running", lambda: pytest.fail("started"))
    stop = threading.Event()
    thread = threading.Thread(target=stop.wait)
    thread.start()
    try:
        assert not worker_fork_server.fork_early()
    finally:
        stop.set()
        thread.join()


def test_a_fork_that_fails_leaves_the_usual_start(monkeypatch: MonkeyPatch) -> None:
    _pretend_loaded(monkeypatch)
    usual = util.spawnv_passfds
    during = []

    def no_socket() -> None:
        during.append(util.spawnv_passfds)
        raise OSError("no writable temporary directory")

    monkeypatch.setattr(threading, "active_count", lambda: 1)
    monkeypatch.setattr(resource_tracker, "ensure_running", lambda: None)
    monkeypatch.setattr(forkserver, "ensure_running", no_socket)
    assert not worker_fork_server.fork_early()
    assert during == [worker_fork_server._fork]
    assert util.spawnv_passfds is usual
