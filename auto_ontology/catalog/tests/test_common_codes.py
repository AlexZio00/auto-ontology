# SPDX-License-Identifier: Apache-2.0

"""공통코드 decoding: finding code tables, choosing a group, annotating."""

from __future__ import annotations

from typing import Any

import pandas as pd

from auto_ontology.catalog import common_codes
from auto_ontology.catalog.common_codes import (
    annotate_common_codes,
    choose_group,
    find_code_tables,
)
from auto_ontology.connectors.base import StatementTimeout

_GROUPS = {
    ("tb_comm_cd", "WH"): {"WH01": "이천 물류센터", "WH02": "부산 물류센터"},
    ("tb_comm_cd", "RTN_RSN"): {"01": "단순변심", "02": "상품불량", "03": "오배송"},
    ("tb_comm_cd", "CHNL"): {"01": "스마트스토어", "02": "쿠팡"},
}


def _columns(rows: list[tuple[str, str, str, str | None]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "table_schema": "public",
                "table_name": t,
                "column_name": c,
                "data_type": dt,
                "description": d,
            }
            for t, c, dt, d in rows
        ]
    )


def test_code_tables_are_found_by_name_or_comment() -> None:
    columns = _columns(
        [
            ("tb_comm_cd", "grp_cd", "varchar", "코드그룹"),
            ("tb_comm_cd", "cd", "varchar", "코드"),
            ("tb_comm_cd", "cd_nm", "varchar", "코드명"),
            ("code_master", "col1", "varchar", "코드그룹"),
            ("code_master", "col2", "varchar", "코드"),
            ("code_master", "col3", "varchar", "코드명"),
            ("tb_item", "item_cd", "varchar", "상품코드"),
        ]
    )
    found = {spec["table"]: spec for spec in find_code_tables(columns)}
    assert set(found) == {"tb_comm_cd", "code_master"}
    assert found["code_master"] == {
        "schema": "public",
        "table": "code_master",
        "group": "col1",
        "code": "col2",
        "name": "col3",
    }


def test_a_unique_covering_group_is_chosen() -> None:
    assert choose_group("wh_cd", {"WH01", "WH02"}, _GROUPS) == ("tb_comm_cd", "WH")


def test_shared_codes_need_the_column_name_to_decide() -> None:
    """01/02 sit in several groups; the column name picks one."""
    assert choose_group("rtn_rsn_cd", {"01", "02"}, _GROUPS) == (
        "tb_comm_cd",
        "RTN_RSN",
    )
    # cust_gb shares no token with any group: undecidable, so left alone.
    assert choose_group("cust_gb", {"01", "02"}, _GROUPS) is None


def test_values_outside_every_group_are_not_decoded() -> None:
    assert choose_group("wh_cd", {"WH01", "WH09"}, _GROUPS) is None


class _Connector:
    dialect = "postgres"

    def __init__(self, distinct: dict[str, list[str]]) -> None:
        self.distinct = distinct
        self.sql: list[str] = []

    def execute(self, sql: str, *_: Any, **__: Any) -> pd.DataFrame:
        self.sql.append(sql)
        if '"cd_nm" AS n' in sql:
            rows = [
                (g, c, n) for (_, g), codes in _GROUPS.items() for c, n in codes.items()
            ]
            return pd.DataFrame(rows, columns=["g", "c", "n"])
        column = sql.split("SELECT DISTINCT ", 1)[1].split(" AS v", 1)[0].strip('"')
        return pd.DataFrame({"v": self.distinct.get(column, [])})


def test_annotation_appends_after_the_comment_label() -> None:
    columns = _columns(
        [
            ("tb_comm_cd", "grp_cd", "varchar", "코드그룹"),
            ("tb_comm_cd", "cd", "varchar", "코드"),
            ("tb_comm_cd", "cd_nm", "varchar", "코드명"),
            ("tb_stock", "wh_cd", "varchar", "창고코드"),
            ("tb_stock", "stock_qty", "integer", "현재고수량"),
            ("tb_cust", "cust_gb", "char", "고객구분"),
        ]
    )
    connector = _Connector({"wh_cd": ["WH01", "WH02"], "cust_gb": ["01", "02"]})

    out = annotate_common_codes(connector, columns).set_index("column_name")

    assert out.loc["wh_cd", "description"] == (
        "창고코드 — 공통코드 WH: WH01=이천 물류센터, WH02=부산 물류센터 "
        "(tb_comm_cd.grp_cd = 'WH')"
    )
    assert out.loc["cust_gb", "description"] == "고객구분"
    assert out.loc["stock_qty", "description"] == "현재고수량"
    # Integer columns are never sampled.
    assert not any("stock_qty" in sql for sql in connector.sql)


def test_annotation_is_idempotent() -> None:
    columns = _columns(
        [
            ("tb_comm_cd", "grp_cd", "varchar", None),
            ("tb_comm_cd", "cd", "varchar", None),
            ("tb_comm_cd", "cd_nm", "varchar", None),
            ("tb_stock", "wh_cd", "varchar", "창고코드"),
        ]
    )
    connector = _Connector({"wh_cd": ["WH01", "WH02"]})
    once = annotate_common_codes(connector, columns)
    twice = annotate_common_codes(connector, once)
    assert once.equals(twice)


_CODE_TABLE = [
    ("tb_comm_cd", "grp_cd", "varchar", None),
    ("tb_comm_cd", "cd", "varchar", None),
    ("tb_comm_cd", "cd_nm", "varchar", None),
]


def test_a_column_with_a_stored_description_is_not_looked_up() -> None:
    """Ingest keeps the stored description, so a lookup would be thrown away."""
    columns = _columns(
        [
            *_CODE_TABLE,
            ("tb_stock", "wh_cd", "varchar", "창고코드"),
            ("tb_stock", "new_wh_cd", "varchar", "새 창고코드"),
        ]
    )
    connector = _Connector({"wh_cd": ["WH01"], "new_wh_cd": ["WH02"]})
    stored = {("public", "tb_stock", "wh_cd")}

    out = annotate_common_codes(connector, columns, stored).set_index("column_name")

    assert out.loc["wh_cd", "description"] == "창고코드"
    assert "공통코드 WH" in out.loc["new_wh_cd", "description"]
    assert sum("DISTINCT" in sql for sql in connector.sql) == 1


def test_nothing_to_look_up_reads_nothing() -> None:
    columns = _columns([*_CODE_TABLE, ("tb_stock", "wh_cd", "varchar", "창고코드")])
    connector = _Connector({})

    annotate_common_codes(connector, columns, {("public", "tb_stock", "wh_cd")})

    assert connector.sql == []


def test_a_table_that_times_out_is_given_up_on() -> None:
    """Its other code columns would scan the same rows; other tables go on."""

    class Slow(_Connector):
        supports_statement_timeout = True

        def execute(self, sql: str, *_: Any, timeout_s: float) -> pd.DataFrame:
            assert timeout_s == common_codes._QUERY_TIMEOUT_S
            frame = super().execute(sql)
            if '"tb_huge"' in sql:
                raise StatementTimeout(timeout_s)
            return frame

    columns = _columns(
        [
            *_CODE_TABLE,
            ("tb_huge", "a_wh_cd", "varchar", "창고코드"),
            ("tb_huge", "b_wh_cd", "varchar", "창고코드"),
            ("tb_stock", "wh_cd", "varchar", "창고코드"),
        ]
    )
    connector = Slow({"wh_cd": ["WH01", "WH02"]})

    out = annotate_common_codes(connector, columns).set_index("column_name")

    assert sum('"tb_huge"' in sql for sql in connector.sql) == 1
    assert out.loc["b_wh_cd", "description"] == "창고코드"
    assert "공통코드 WH" in out.loc["wh_cd", "description"]


def test_oracle_gets_its_own_row_limit_and_upper_case_names() -> None:
    class Oracle(_Connector):
        dialect = "oracle"

        def execute(self, sql: str, *_: Any, **__: Any) -> pd.DataFrame:
            assert "LIMIT" not in sql
            assert "FETCH FIRST" in sql
            return super().execute(sql).rename(columns=str.upper)

    columns = _columns([*_CODE_TABLE, ("tb_stock", "wh_cd", "varchar", "창고코드")])

    out = annotate_common_codes(Oracle({"wh_cd": ["WH01"]}), columns)

    assert "공통코드 WH" in out.set_index("column_name").loc["wh_cd", "description"]
