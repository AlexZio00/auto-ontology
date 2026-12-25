# SPDX-License-Identifier: Apache-2.0

"""Column profiling behaviour that only this edition has.

Kept out of ``test_visit_enter.py`` so that file stays the one from upstream and
merges without conflicts.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from auto_ontology.semantic.tests.test_visit_enter import (  # noqa: F401
    TABLE,
    _CappedConnector,
    _mock_connector,
    _profile,
    _reset_breaker,
    first_rows_sampling,
    no_database_transaction,
    store_distinct_ratios,
    store_empty_marks,
    store_key_values,
    store_samples_complete,
)
from auto_ontology.semantic.visit_enter import (
    _sampling_breaker,
    calculate_columns_profiling,
)


@patch("auto_ontology.semantic.visit_enter.store_column_date_formats")
@patch("auto_ontology.semantic.visit_enter.store_column_uniqueness")
@patch("auto_ontology.semantic.visit_enter.store_column_sample_values")
def test_korean_mode_probes_distinct_even_with_full_top_n(
    mock_store_samples: MagicMock,
    mock_store_unique: MagicMock,
    mock_store_dates: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Korean mode: a category whose sample fills the top 5 still gets its rare values."""
    monkeypatch.setenv("AUTO_ONTOLOGY_LANGUAGE", "ko")
    sample_df = pd.DataFrame(
        {"wh_nm": ["이천", "부산", "대구", "광주", "대전", "이천"]}
    )
    distinct_df = pd.DataFrame(
        {"wh_nm": ["이천", "부산", "대구", "광주", "대전", "제주"]}
    )
    connector = _mock_connector()
    connector.execute.side_effect = [sample_df, distinct_df]

    table = {"id": "t1", "name": "tb_wh", "schema_name": "public"}
    result = calculate_columns_profiling(
        table, [{"name": "wh_nm", "data_type": "varchar"}], connector
    )

    assert connector.execute.call_count == 2
    assert "제주" in result["wh_nm"]["sample_values"]


@patch("auto_ontology.semantic.visit_enter.store_column_date_formats")
@patch("auto_ontology.semantic.visit_enter.store_column_uniqueness")
@patch("auto_ontology.semantic.visit_enter.store_column_sample_values")
def test_korean_mode_infers_compact_integer_dates(
    mock_store_samples: MagicMock,
    mock_store_unique: MagicMock,
    mock_store_dates: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTO_ONTOLOGY_LANGUAGE", "ko")
    sample_df = pd.DataFrame(
        {"ord_ymd": [20240105, 20240212, 20240105], "qty": [12, 3, 40]}
    )
    connector = _mock_connector()
    connector.execute.side_effect = [sample_df]

    table = {"id": "t1", "name": "tb_ord", "schema_name": "public"}
    result = calculate_columns_profiling(
        table,
        [
            {"name": "ord_ymd", "data_type": "integer"},
            {"name": "qty", "data_type": "integer"},
        ],
        connector,
    )

    assert result["ord_ymd"]["format"] == "YYYYMMDD"
    assert result["qty"]["format"] is None


class _WideTable(_CappedConnector):
    """A table of repeating text columns; the probe of a slow one times out."""

    def __init__(self, *slow: str) -> None:
        super().__init__()
        self.slow = slow

    def execute(self, sql: str, timeout_s: float | None = None) -> pd.DataFrame:
        self.calls.append((sql, timeout_s))
        if "DISTINCT" not in sql:
            return pd.DataFrame({name: ["x", "x", "y"] for name in "abcdefgh"})
        if any(f'"{name}"' in sql or f"`{name}`" in sql for name in self.slow):
            raise TimeoutError("cancelled")
        return pd.DataFrame({"v": ["x", "y"]})


_WIDE_COLUMNS = [{"name": name, "data_type": "text"} for name in "abcdefgh"]


@patch("auto_ontology.semantic.visit_enter.store_column_date_formats")
@patch("auto_ontology.semantic.visit_enter.store_column_uniqueness")
@patch("auto_ontology.semantic.visit_enter.store_column_sample_values")
def test_a_quick_probe_between_slow_ones_does_not_hide_them(*_mocks) -> None:
    wide = _WideTable("a", "c", "e", "g")

    _profile(TABLE, _WIDE_COLUMNS, wide)

    probes = [sql for sql, _ in wide.calls if "DISTINCT" in sql]
    # a, b, c, d, e: the third timeout ends them.
    assert len(probes) == 5
    assert _sampling_breaker.distinct_is_open(wide)
    assert not _sampling_breaker.is_open(wide)


@patch("auto_ontology.semantic.visit_enter.store_column_date_formats")
@patch("auto_ontology.semantic.visit_enter.store_column_uniqueness")
@patch("auto_ontology.semantic.visit_enter.store_column_sample_values")
def test_a_table_whose_probes_all_answer_clears_the_streak(*_mocks) -> None:
    _profile(TABLE, _WIDE_COLUMNS, _WideTable("a", "c"))
    _profile(TABLE, _WIDE_COLUMNS, _WideTable())
    _profile(TABLE, _WIDE_COLUMNS, _WideTable("a", "c"))

    assert not _sampling_breaker.distinct_is_open(_WideTable())


def test_one_outage_across_many_workers_does_not_stop_sampling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The queries of tables compiled side by side all fail in one short outage."""
    monkeypatch.setenv("SEMANTIC_COMPILE_WORKERS", "8")
    connector = _CappedConnector()

    for _ in range(7):
        _sampling_breaker.record_failure(connector, TimeoutError("cancelled"))
    assert not _sampling_breaker.is_open(connector)

    _sampling_breaker.record_failure(connector, TimeoutError("cancelled"))
    assert _sampling_breaker.is_open(connector)
