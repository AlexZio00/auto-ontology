# SPDX-License-Identifier: Apache-2.0

"""The counting in ``korean_eval/compare_versions.py``."""

from __future__ import annotations

import pytest

from dev_tools.korean_eval.compare_versions import (
    _score,
    compare,
    model_settings,
    read_env_file,
    sign_test,
)


def test_compare_counts_questions_whose_share_of_right_runs_changed() -> None:
    before = [{"a": True, "b": True, "c": False}, {"a": True, "b": False, "c": False}]
    after = [{"a": False, "b": True, "c": True}, {"a": False, "b": False, "c": True}]

    result = compare(before, after)

    assert (result["before"], result["after"]) == ([2, 1], [2, 1])
    assert (result["gained"], result["lost"]) == (["c"], ["a"])
    assert result["difference_pp"] == 0
    assert result["p"] == 1.0


def test_a_question_missing_from_one_run_is_left_out() -> None:
    result = compare([{"a": True, "b": True}], [{"a": True}])

    assert result["questions"] == 1
    assert result["difference_pp"] == 0


def test_no_common_question_is_no_difference() -> None:
    assert compare([{"a": True}], [{"b": True}])["questions"] == 0


@pytest.mark.parametrize(
    ("gained", "lost", "p"), [(0, 0, 1.0), (0, 5, 0.0625), (3, 3, 1.0), (10, 1, 0.0117)]
)
def test_sign_test(gained: int, lost: int, p: float) -> None:
    assert sign_test(gained, lost) == pytest.approx(p, abs=1e-3)


def test_env_file_values_lose_their_quotes(tmp_path) -> None:
    path = tmp_path / ".env"
    path.write_text(
        "# A=1\nB='two # 2'\n\nC=x=y  # local\nnot a setting\n"
        "D=   # unset\nexport E=a#b\n"
    )
    expected = {"B": "two # 2", "C": "x=y", "D": "", "E": "a#b"}
    assert read_env_file(path) == expected


def test_a_reply_without_an_answer_is_not_scored() -> None:
    answer = {"error": None, "sql_code": None, "response": None}
    assert _score({"gold_sql": "SELECT 1"}, answer, "false") is None


def test_settings_that_shape_the_answers_name_the_store() -> None:
    env = {"LLM_REASONING_EFFORT": "low", "EMBED_API_KEY": "secret", "HOME": "/"}
    assert model_settings(env) == {"LLM_REASONING_EFFORT": "low"}
