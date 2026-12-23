# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""User-facing labels for pipeline node names.

Lives next to ``pipeline.py`` (the source of truth for node names)
rather than in ``auto_ontology.server.chat`` so the agent pipeline itself — e.g.
``main.py``'s ``stream_agent_response`` when it builds the final
``thoughts`` summary — can use the same labels without depending on the
server layer. ``auto_ontology.server.chat.helpers`` re-exports this for the router.

1-to-1 with the nodes added inside ``create_steps``. Unknown
nodes fall through to the raw node_name in callers so we never display a
blank thinking step.
"""

from __future__ import annotations

from auto_ontology.utils.language import is_korean

NODE_LABELS: dict[str, str] = {
    "react_sql_agent": "Searching the data and writing SQL",
    "format_and_respond": "Formatting response",
    "unconstructable_sql_response": "SQL could not be constructed",
}

KOREAN_NODE_LABELS: dict[str, str] = {
    "react_sql_agent": "데이터 검색 및 SQL 작성 중",
    "format_and_respond": "답변 정리 중",
    "unconstructable_sql_response": "SQL을 만들 수 없음",
}


def node_label(node_name: str) -> str:
    """Label for *node_name* in the deployment language; the raw name if unknown."""
    labels = KOREAN_NODE_LABELS if is_korean() else NODE_LABELS
    return labels.get(node_name, NODE_LABELS.get(node_name, node_name))


__all__ = ["KOREAN_NODE_LABELS", "NODE_LABELS", "node_label"]
