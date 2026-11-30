"""One normalized listing, whatever the source."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Record:
    source: str  # yad2 | madlan | facebook_group | facebook_marketplace
    id: str
    url: str
    deal: str | None  # rent | sale | None (unknown, e.g. a Facebook post we could not classify)
    price: int | None = None
    rooms: float | None = None
    sqm: float | None = None
    floor: int | None = None
    city: str | None = None
    neighborhood: str | None = None
    street: str | None = None
    house_number: str | None = None
    lat: float | None = None
    lon: float | None = None
    property_type: str | None = None
    seller_type: str | None = None  # private | agency | developer ...
    title: str | None = None
    description: str | None = None
    site_created_at: str | None = None
    site_updated_at: str | None = None
    images: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)
    # Part of the crawl this record came from (e.g. "region:3"). Used to decide what was removed:
    # only listings of a scope that was crawled completely can be marked removed.
    scope: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)
