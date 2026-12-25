"""School holidays: parse the response of the German school holidays API (v2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Holiday:
    name: str
    state: str
    start: date
    end: date


def parse_school_holidays(items: list[dict]) -> list[Holiday]:
    """Parse API items. ``start`` and ``end`` are calendar days: only the date part counts, both
    days inclusive, without time zone conversion (the ``Z`` timestamp would otherwise fall on the
    wrong local day)."""
    result: list[Holiday] = []
    for item in items:
        try:
            result.append(
                Holiday(
                    name=item.get("name_cp") or item.get("name") or item["slug"],
                    state=item.get("stateCode", ""),
                    start=date.fromisoformat(item["start"][:10]),
                    end=date.fromisoformat(item["end"][:10]),
                )
            )
        except (KeyError, ValueError, TypeError):
            continue
    return result


def date_ranges(holidays: list[Holiday]) -> list[tuple[date, date]]:
    return [(h.start, h.end) for h in holidays]
