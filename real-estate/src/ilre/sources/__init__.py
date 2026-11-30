"""Sources. Each one crawls, upserts into the Store, and marks removed listings only after a
complete crawl of the part it covers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SourceReport:
    source: str
    ok: bool = True
    requests: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    removed: int = 0
    incomplete: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def add(self, counts: dict[str, int]) -> None:
        for k, v in counts.items():
            self.counts[k] = self.counts.get(k, 0) + v

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source, "ok": self.ok, "requests": self.requests, "counts": self.counts,
            "removed": self.removed, "incomplete": self.incomplete, "errors": self.errors, "notes": self.notes,
        }
