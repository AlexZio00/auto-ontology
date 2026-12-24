# SPDX-License-Identifier: Apache-2.0

"""How the Korean evaluation decides that a result is the gold result."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_PATH = Path(__file__).parents[1] / "korean_eval" / "run_eval.py"
_SPEC = importlib.util.spec_from_file_location("korean_run_eval", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
run_eval = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(run_eval)

GOLD = [["서울", "10"], ["부산", "20"]]


def _match(pred: list[list], gold: list[list] = GOLD, ordered: bool = False) -> bool:
    return run_eval.results_match(gold, pred, order_matters=ordered)


def test_values_beside_the_wrong_name_do_not_match() -> None:
    assert not _match([["서울", "20"], ["부산", "10"]])


def test_row_and_column_order_and_extra_columns_do_not_matter() -> None:
    assert _match([["부산", "20"], ["서울", "10"]])
    assert _match([["10", "서울"], ["20", "부산"]])
    assert _match([["1", "서울", "10"], ["2", "부산", "20"]])


def test_row_order_matters_when_the_question_asks_for_it() -> None:
    assert _match(GOLD, ordered=True)
    assert not _match([["부산", "20"], ["서울", "10"]], ordered=True)


def test_a_later_column_can_be_the_one_that_fits() -> None:
    """The first column with the same values is not the one that pairs up."""
    gold = [["a", "1"], ["b", "2"]]
    assert _match([["a", "2", "1"], ["b", "1", "2"]], gold)
