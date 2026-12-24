# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import json
from typing import Any

import pytest

from auto_ontology.utils.json_text import dump_json


def test_korean_is_written_as_itself() -> None:
    assert dump_json({"이름": "서울"}) == '{"이름": "서울"}'


@pytest.mark.parametrize(
    "value",
    [
        {"a": "서울", "b": [1, 2.5, None, True]},
        'quote " slash \\ tab \t newline \n nul \x00',
        "next line \x85 separators \u2028 \u2029",
        "emoji 😀",
        "half a pair \ud83d",
    ],
)
def test_reads_back_the_same_and_stays_on_one_line(value: Any) -> None:
    text = dump_json(value)

    assert json.loads(text) == value
    assert len(text.splitlines()) == 1
    text.encode()


def test_options_are_passed_on() -> None:
    assert dump_json({"a": 1}, separators=(",", ":")) == '{"a":1}'
    with pytest.raises(ValueError):
        dump_json(float("inf"), allow_nan=False)
