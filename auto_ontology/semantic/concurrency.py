# SPDX-License-Identifier: Apache-2.0

"""How many model calls semantic compilation makes at once.

Each stage has its own number of workers, from 1 to 4, chosen for a shared
hosted endpoint. A model server of one's own is often sized for another number
of requests, and a stage that sends it two at a time leaves the rest idle.
``SEMANTIC_COMPILE_WORKERS`` gives every stage the same number; unset, each
keeps its own.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

_DEFAULT_MAX_INFLIGHT = 6


def _positive_int(name: str) -> int | None:
    """The whole number above zero in env var *name*, else ``None``."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    if raw.isascii() and raw.isdigit() and int(raw) > 0:
        return int(raw)
    logger.warning("%s must be a whole number above 0, got %r; ignoring it", name, raw)
    return None


def stage_workers(default: int) -> int:
    """How many workers a stage runs: ``SEMANTIC_COMPILE_WORKERS``, else *default*."""
    return _positive_int("SEMANTIC_COMPILE_WORKERS") or default


def max_inflight() -> int:
    """The most model calls one compilation has open at a time.

    ``SEMANTIC_LLM_MAX_INFLIGHT`` when set (0 is no limit). Otherwise 6, or
    more where ``SEMANTIC_COMPILE_WORKERS`` asks for more: stages nest, so the
    workers multiply and this is what holds the total.
    """
    raw = os.environ.get("SEMANTIC_LLM_MAX_INFLIGHT", "").strip()
    if raw:
        return int(raw)
    return max(_DEFAULT_MAX_INFLIGHT, stage_workers(1))
