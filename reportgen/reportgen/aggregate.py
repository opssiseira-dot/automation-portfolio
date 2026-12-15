"""Aggregation: deterministic summaries, sorted so output is reproducible."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable

from .load import Row


@dataclass(frozen=True)
class Summary:
    total: float
    count: int
    mean: float
    maximum: float
    minimum: float
    by_category: dict[str, float]
    by_month: dict[str, float]
    top_category: str

    def as_dict(self) -> dict:
        return {
            "total": round(self.total, 2),
            "count": self.count,
            "mean": round(self.mean, 2),
            "maximum": round(self.maximum, 2),
            "minimum": round(self.minimum, 2),
            "by_category": {k: round(v, 2) for k, v in self.by_category.items()},
            "by_month": {k: round(v, 2) for k, v in self.by_month.items()},
            "top_category": self.top_category,
        }


def summarize(rows: Iterable[Row]) -> Summary:
    data = list(rows)
    if not data:
        raise ValueError("cannot summarize zero rows")
    by_category: dict[str, float] = defaultdict(float)
    by_month: dict[str, float] = defaultdict(float)
    for row in data:
        by_category[row.category] += row.value
        by_month[row.day.strftime("%Y-%m")] += row.value
    total = sum(r.value for r in data)
    ordered_category = dict(sorted(by_category.items(), key=lambda kv: (-kv[1], kv[0])))
    return Summary(
        total=total,
        count=len(data),
        mean=total / len(data),
        maximum=max(r.value for r in data),
        minimum=min(r.value for r in data),
        by_category=ordered_category,
        by_month=dict(sorted(by_month.items())),
        top_category=next(iter(ordered_category)),
    )
