"""Cell protection when exporting to CSV or Excel."""
from __future__ import annotations

import re
from typing import Any

_FORMULA = re.compile(r"^(?:[=@\t\r]|[+-](?![\d ]))")


def safe_cell(value: Any) -> Any:
    """Stop third-party text (e.g. a name like '=HYPERLINK(...)') from becoming a formula."""
    if isinstance(value, str) and _FORMULA.match(value):
        return "'" + value
    return value
