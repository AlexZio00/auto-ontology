# SPDX-License-Identifier: Apache-2.0

"""How many workers and open model calls a compilation gets."""

from __future__ import annotations

import pytest

from auto_ontology.semantic.concurrency import max_inflight, stage_workers


@pytest.fixture(autouse=True)
def _unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SEMANTIC_COMPILE_WORKERS", raising=False)
    monkeypatch.delenv("SEMANTIC_LLM_MAX_INFLIGHT", raising=False)


def test_unset_keeps_each_stage_and_the_limit_as_they_were() -> None:
    assert [stage_workers(n) for n in (1, 2, 3, 4)] == [1, 2, 3, 4]
    assert max_inflight() == 6


@pytest.mark.parametrize(("workers", "limit"), [("2", 6), ("8", 8)])
def test_one_setting_sizes_every_stage(
    monkeypatch: pytest.MonkeyPatch, workers: str, limit: int
) -> None:
    monkeypatch.setenv("SEMANTIC_COMPILE_WORKERS", workers)
    assert {stage_workers(n) for n in (1, 2, 3, 4)} == {int(workers)}
    assert max_inflight() == limit


def test_an_explicit_limit_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEMANTIC_COMPILE_WORKERS", "8")
    monkeypatch.setenv("SEMANTIC_LLM_MAX_INFLIGHT", "4")
    assert max_inflight() == 4


@pytest.mark.parametrize("value", ["0", "-1", "many", "1.5"])
def test_an_unusable_value_is_ignored(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("SEMANTIC_COMPILE_WORKERS", value)
    assert stage_workers(3) == 3
