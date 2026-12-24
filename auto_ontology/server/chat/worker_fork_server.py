# SPDX-License-Identifier: Apache-2.0

"""Fork the chat workers' fork server from the API server, before it is one.

``multiprocessing`` starts the fork server as a new Python, which imports the
agent for itself (``worker_preload``). The API server imports nearly the same
modules, so the two hold them twice. Forked from the API server instead, once
that has the modules and nothing else, the fork server shares those pages.

A process is safe to fork only while it holds no connection and runs no Python
thread, so this is for the program's first lines: ``python -m
auto_ontology.server`` calls it before it imports a router. Every other way to
start the API (``uvicorn ... --factory``, tests) skips it, and the first worker
then starts the fork server the usual way. So does the next worker if the
forked one dies: only the first start is changed here.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from collections.abc import Sequence
from multiprocessing import forkserver, resource_tracker, util

from auto_ontology.server.chat.worker import worker_start_method

logger = logging.getLogger(__name__)


def fork_early() -> bool:
    """Load the agent here and fork the fork server; whether that was done."""
    if sys.platform != "linux" or worker_start_method() != "forkserver":
        return False

    from auto_ontology.server.chat import worker_preload  # noqa: F401

    if threading.active_count() > 1:
        # A lock another thread holds now would stay locked in every worker.
        logger.warning(
            "Threads are running already; the chat workers' fork server will "
            "load the agent for itself"
        )
        return False

    # ``ensure_running`` makes the socket and the pipe, starts the process with
    # this one function and keeps its pid. Only the function is replaced, and
    # only for this call, so all that follows is ``multiprocessing``'s own.
    spawn = util.spawnv_passfds
    try:
        # Started with the same function, and has to be a program of its own.
        resource_tracker.ensure_running()
        util.spawnv_passfds = _fork
        forkserver.ensure_running()
    except OSError:
        logger.warning(
            "Could not fork the chat workers' fork server; the first worker "
            "will start one",
            exc_info=True,
        )
        return False
    finally:
        util.spawnv_passfds = spawn
    return True


def _fork(_path: str, _args: Sequence[str], passfds: Sequence[int]) -> int:
    """Stand in for ``util.spawnv_passfds``: the pid of a fork, not a new program."""
    pid = os.fork()
    if pid:
        return pid
    code = 1
    try:
        _serve(*passfds)
        code = 0
    except SystemExit:
        code = 0  # how ``forkserver.main`` ends once the API server is gone
    except BaseException:  # noqa: BLE001 - nothing above may run in this process
        logger.exception("The chat workers' fork server stopped")
    finally:
        os._exit(code)


def _serve(listener_fd: int, alive_r: int) -> None:
    """Be the fork server, holding only what a newly started one would."""
    # Above all the write end of the "alive" pipe: with that open here, this
    # process would not notice the API server exit and would outlive it.
    _close_fds_except({0, 1, 2, listener_fd, alive_r})
    # Copied while ``ensure_running`` holds it.
    forkserver._forkserver._lock = threading.Lock()
    # The tracker is the API server's child; a worker is sent its descriptor.
    resource_tracker._resource_tracker._fd = None
    resource_tracker._resource_tracker._pid = None
    forkserver.main(listener_fd, alive_r, None)


def _close_fds_except(keep: set[int]) -> None:
    for name in os.listdir("/proc/self/fd"):
        fd = int(name)
        if fd not in keep:
            try:
                os.close(fd)
            except OSError:
                pass  # the one that listed the directory
