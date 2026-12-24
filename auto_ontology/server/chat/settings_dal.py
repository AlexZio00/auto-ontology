# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Read user-configured acronyms and custom prompts from the Auto Ontology metadata DB.

The frontend manages these via Prisma (`acronyms` and `prompts` tables in the
same Postgres instance the backend uses); the chat router pulls them on every
request and injects them into the text-to-SQL agent payload, so the client no
longer needs to ship them on the wire.
"""

from __future__ import annotations

import logging

from auto_ontology.dal.session import query_on_its_own
from auto_ontology.infra.postgres import FRONTEND_SCHEMA

logger = logging.getLogger(__name__)


def fetch_acronyms() -> list[dict[str, str]]:
    """Return acronyms as ``[{"name": ..., "description": ...}, ...]``.

    Shape matches the ``acronyms`` field of the text-to-SQL payload.
    """
    try:
        return query_on_its_own(
            f"SELECT name, description FROM {FRONTEND_SCHEMA}.acronyms ORDER BY created_at"
        )
    except Exception:
        # Settings are best-effort: a DB hiccup here must not break chat.
        logger.exception("Failed to fetch acronyms; continuing with empty list")
        return []


def fetch_custom_prompts() -> str:
    """Return all stored prompts joined into one string (blank if none).

    The agent embeds this verbatim into the system prompt
    (see ``auto_ontology.retrieval.text_to_sql.main._build_state``).
    """
    try:
        rows = query_on_its_own(f"SELECT content FROM {FRONTEND_SCHEMA}.prompts")
    except Exception:
        logger.exception("Failed to fetch custom prompts; continuing with empty string")
        return ""

    contents = [row["content"] for row in rows if row["content"]]
    return "\n\n".join(contents)
