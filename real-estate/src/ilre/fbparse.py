"""Best-effort extraction of deal, price, rooms, size and city from free Hebrew text
(Facebook group posts are not structured). Everything here is a guess; the raw text is kept."""

from __future__ import annotations

import re
from functools import lru_cache

from israel_scraping.locations import all_cities

RENT_WORDS = ("להשכרה", "השכרה", "לשכירות", "שכירות", "סאבלט", "סבלט", "שכ\"ד", "שכר דירה", "מתפנה", "for rent")
SALE_WORDS = ("למכירה", "מכירה", "נמכרת", "נמכר", "for sale")
SEARCH_WORDS = ("מחפש", "מחפשת", "מחפשים", "מחפשות", "looking for")

_NUM = r"\d{1,3}(?:[,.]\d{3})+|\d+(?:\.\d+)?"
_CURRENCY = r"(?:₪|ש\"ח|ש״ח|שח|שקל(?:ים)?|nis|ils)"
_PRICE_AFTER = re.compile(rf"({_NUM})\s*(k|K|אלף|מיליון|מליון|מ'|m)?\s*{_CURRENCY}", re.IGNORECASE)
_PRICE_BEFORE = re.compile(rf"(?:{_CURRENCY}|מחיר|שכירות|שכ\"ד)\s*[:\-]?\s*({_NUM})\s*(k|K|אלף|מיליון|מליון|m)?", re.IGNORECASE)
_ROOMS = re.compile(r"(\d(?:[.,]5)?)\s*(?:חדרים|חד׳|חד'|חד\b|rooms?)", re.IGNORECASE)
_ROOMS_WORDS = {"חדר וחצי": 1.5, "שני חדרים": 2, "שלושה חדרים": 3, "ארבעה חדרים": 4, "חמישה חדרים": 5}
_SQM = re.compile(r"(\d{2,4})\s*(?:מ\"ר|מ״ר|מ'ר|מטר(?:ים)?|מ\b|sqm|m2|מר\b)", re.IGNORECASE)


def _number(text: str, unit: str | None) -> float | None:
    text = text.replace(",", "")
    if text.count(".") == 1 and len(text.split(".")[1]) == 3 and not unit:
        text = text.replace(".", "")  # 5.500 written with a dot as thousands separator
    try:
        value = float(text)
    except ValueError:
        return None
    unit = (unit or "").lower()
    if unit in ("k", "אלף"):
        value *= 1_000
    elif unit in ("מיליון", "מליון", "m", "מ'"):
        value *= 1_000_000
    return value


def guess_deal(text: str, hint: str | None = None) -> str | None:
    low = text.lower()
    rent = sum(low.count(w) for w in RENT_WORDS)
    sale = sum(low.count(w) for w in SALE_WORDS)
    if rent > sale:
        return "rent"
    if sale > rent:
        return "sale"
    return hint


def is_wanted_ad(text: str) -> bool:
    """A post by someone *looking for* an apartment, not offering one."""
    head = text[:80]
    return any(w in head for w in SEARCH_WORDS)


def guess_price(text: str, deal: str | None) -> int | None:
    candidates: list[float] = []
    for rx in (_PRICE_AFTER, _PRICE_BEFORE):
        for m in rx.finditer(text):
            value = _number(m.group(1), m.group(2))
            if value:
                candidates.append(value)
    if not candidates:
        return None
    lo, hi = (500, 100_000) if deal == "rent" else (100_000, 100_000_000) if deal == "sale" else (500, 1e8)
    plausible = [c for c in candidates if lo <= c <= hi]
    return int(plausible[0]) if plausible else None


def guess_rooms(text: str) -> float | None:
    for words, value in _ROOMS_WORDS.items():
        if words in text:
            return value
    m = _ROOMS.search(text)
    if m:
        value = float(m.group(1).replace(",", "."))
        return value if 1 <= value <= 12 else None
    return None


def guess_sqm(text: str) -> float | None:
    m = _SQM.search(text)
    if m:
        value = float(m.group(1))
        return value if 10 <= value <= 2000 else None
    return None


ALIASES = {
    "תל אביב": "תל אביב יפו", "תל-אביב": "תל אביב יפו", 'ת"א': "תל אביב יפו", "ת״א": "תל אביב יפו",
    "יפו": "תל אביב יפו", "י-ם": "ירושלים", 'ב"ש': "באר שבע", "ב״ש": "באר שבע", 'ראשל"צ': "ראשון לציון",
    "ראשל״צ": "ראשון לציון", 'פ"ת': "פתח תקווה", "פ״ת": "פתח תקווה", "פתח תקוה": "פתח תקווה",
    "רמת-גן": "רמת גן", "בת-ים": "בת ים", "כפר-סבא": "כפר סבא", "מודיעין": "מודיעין מכבים רעות",
}


@lru_cache(maxsize=1)
def _city_patterns() -> list[tuple[str, re.Pattern]]:
    # Only places big enough to be unambiguous: short names of tiny villages ("עלי", "מתן") are
    # ordinary words in a post.
    names = {c.name_he: c.name_he for c in all_cities() if c.popularity >= 5_000 and len(c.name_he) >= 3}
    for alias, full in ALIASES.items():
        if full in names:
            names[alias] = full
    ordered = sorted(names.items(), key=lambda kv: -len(kv[0]))
    return [(full, re.compile(rf"(?:^|[\s,.()\-/])[בלמהו]?{re.escape(alias)}(?=$|[\s,.()\-/!?])"))
            for alias, full in ordered]


def guess_city(text: str, hint: str | None = None) -> str | None:
    for full, rx in _city_patterns():
        if rx.search(text):
            return full
    return hint
