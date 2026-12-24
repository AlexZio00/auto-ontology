# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""JSON text that writes a character as itself instead of as an escape.

``json.dumps`` spells every character outside ASCII ``\\uXXXX``. That is six
bytes for a Korean letter that takes three in UTF-8, and seven once the text is
itself a string inside another JSON document, as a query result is. A reader
that parses the JSON sees the same value either way.
"""

from __future__ import annotations

import json
from typing import Any

# Line ends to ``str.splitlines()``, which some clients split a stream with,
# though not to JSON or to server-sent events.
_LINE_ENDS = {"\x85": "\\u0085", "\u2028": "\\u2028", "\u2029": "\\u2029"}


def dump_json(value: Any, **options: Any) -> str:
    """``json.dumps(value, **options)`` with characters written as themselves."""
    text = json.dumps(value, ensure_ascii=False, **options)
    # Not str.translate, which takes far longer than writing the text.
    for character, escape in _LINE_ENDS.items():
        text = text.replace(character, escape)
    try:
        text.encode()
    except UnicodeEncodeError:
        # Half of a surrogate pair, from a damaged value, has no UTF-8 bytes
        # and could be neither sent nor stored; its escape can.
        return json.dumps(value, **options)
    return text


__all__ = ["dump_json"]
