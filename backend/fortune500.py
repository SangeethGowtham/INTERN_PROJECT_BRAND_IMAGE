"""
brand_registry.py (fortune500.py)
──────────────────────────────────
Brand Recognition System — dynamically built from the LogoDet-3K dataset.

This module scans ALL 7 LogoDet-3K category folders at startup and builds
a complete brand registry.  Static lists are kept as a fast fallback when
the dataset directory is unavailable.

Categories scanned:
  Food / Leisure / Medical / Necessities / Others / Sports / Transportation
"""

import os
import re

# ── Paths ─────────────────────────────────────────────────────────────────────
_BACKEND_DIR  = os.path.dirname(os.path.abspath(__file__))
_DATASET_DIR  = os.path.abspath(os.path.join(_BACKEND_DIR, "..", "LogoDet-3K"))
_CATEGORIES   = ["Food", "Leisure", "Medical", "Necessities", "Others", "Sports", "Transportation"]

# ── Dynamic dataset brand discovery ──────────────────────────────────────────

def _scan_dataset_brands() -> list[dict]:
    """
    Walk every LogoDet-3K category folder and return a list of
    { name, source, category } dicts — one entry per unique brand folder.
    """
    brands: list[dict] = []
    seen_norm: set[str] = set()

    if not os.path.isdir(_DATASET_DIR):
        return brands

    for category in _CATEGORIES:
        cat_path = os.path.join(_DATASET_DIR, category)
        if not os.path.isdir(cat_path):
            continue
        try:
            with os.scandir(cat_path) as it:
                for entry in it:
                    if not entry.is_dir():
                        continue
                    raw_name = entry.name
                    # strip version suffixes like "-1", "-2"
                    clean_name = re.sub(r"-\d+$", "", raw_name).strip()
                    norm = clean_name.lower().strip()
                    if norm in seen_norm:
                        continue
                    seen_norm.add(norm)
                    brands.append({
                        "name":     clean_name,
                        "source":   "dataset",
                        "category": category,
                    })
        except OSError:
            pass

    return brands


# Build at import time — fast (pure os.scandir, no I/O beyond directory listing)
DATASET_BRANDS_META: list[dict] = _scan_dataset_brands()

# ── Static fallback lists (used when dataset unavailable) ─────────────────────

_STATIC_DATASET = [
    # Electronics
    "Apple", "IBM", "Intel", "Canon", "ASUS", "Sony", "Logitech",
    "Epson", "Panasonic", "Philips", "BlackBerry", "HTC", "Ericsson",
    "Gigabyte", "BenQ",
    # Transportation
    "BMW", "Toyota", "Chevrolet", "ExxonMobil", "Chevron",
    "Hyundai", "Mazda", "Bridgestone", "Continental",
    "Lamborghini", "Maserati", "Bentley", "Citroen",
    # Food
    "McDonald's", "Starbucks", "Coca-Cola", "Heineken", "Nestle",
    "General Mills", "Heinz", "Pepsi", "Chipotle Mexican Grill",
    "IHOP", "Applebee's", "Hardee's", "Boston Market", "Cinnabon",
    "Corona", "Budweiser", "Guinness",
    # Fashion / Clothes
    "Nike", "Adidas", "Gap", "Guess", "Calvin Klein", "Tommy Hilfiger",
    "Hugo Boss", "Armani", "Prada", "Versace", "Columbia",
    "Converse", "Hanes", "Ralph Lauren", "Timberland",
    "Under Armour", "Zara", "Abercrombie & Fitch", "American Eagle", "Burberry",
    # Sports
    "Asics", "Wilson", "Callaway",
    # Others
    "Costco", "General Electric", "Marriott International",
    "Colgate", "Carrefour", "Cargill",
]

_STATIC_API = [
    "Walmart", "Amazon", "Microsoft", "Alphabet", "AT&T",
    "Meta Platforms", "Tesla", "Netflix", "Nvidia", "Uber Technologies",
    "Airbnb", "Spotify", "Twitter", "Snap", "PayPal Holdings",
    "Visa", "Mastercard", "JPMorgan Chase", "Goldman Sachs Group",
    "Bank of America", "Wells Fargo", "Citigroup",
    "Samsung", "SAP", "Adobe Systems", "Siemens",
    "Walmart", "Target", "FedEx", "UPS", "Delta Air Lines",
    "American Airlines Group", "Southwest Airlines",
    "Boeing", "Lockheed Martin", "Raytheon Technologies",
    "Pfizer", "Johnson & Johnson", "Merck", "Abbott Laboratories",
    "Procter & Gamble", "Colgate-Palmolive", "Kimberly-Clark",
    "Home Depot", "Lowe's", "Best Buy",
    "Hilton", "Marriott", "Hyatt Hotels",
]

# ── Merged brand lists ────────────────────────────────────────────────────────

def _build_all_brands() -> list[dict]:
    """Return complete brand list with source labels."""
    all_brands: list[dict] = []
    seen: set[str] = set()

    # 1. Dynamic dataset brands (highest priority)
    for b in DATASET_BRANDS_META:
        k = b["name"].lower().strip()
        if k not in seen:
            seen.add(k)
            all_brands.append({"name": b["name"], "source": "dataset", "category": b.get("category", "")})

    # 2. Static dataset fallback (if dataset folder not found)
    if not DATASET_BRANDS_META:
        for name in _STATIC_DATASET:
            k = name.lower().strip()
            if k not in seen:
                seen.add(k)
                all_brands.append({"name": name, "source": "dataset", "category": ""})

    # 3. API brands
    for name in _STATIC_API:
        k = name.lower().strip()
        if k not in seen:
            seen.add(k)
            all_brands.append({"name": name, "source": "api", "category": ""})

    return all_brands


ALL_BRANDS_META: list[dict] = _build_all_brands()

# Plain name lists
DATASET_BRANDS: list[str] = [b["name"] for b in ALL_BRANDS_META if b["source"] == "dataset"]
API_BRANDS:     list[str] = [b["name"] for b in ALL_BRANDS_META if b["source"] == "api"]
ALL_BRANDS:     list[str] = [b["name"] for b in ALL_BRANDS_META]

# Fast normalised lookup sets
_ALL_NORM:  set[str]  = {n.lower().strip() for n in ALL_BRANDS}
_ALL_LOWER: list[str] = [n.lower().strip() for n in ALL_BRANDS]

# Category lookup map: norm_name → category
_CATEGORY_MAP: dict[str, str] = {
    b["name"].lower().strip(): b.get("category", "")
    for b in ALL_BRANDS_META
}

print(f"[brand_registry] Loaded {len(DATASET_BRANDS)} dataset brands + {len(API_BRANDS)} API brands "
      f"({len(ALL_BRANDS)} total) from LogoDet-3K scan.")


# ── Public API (backwards-compatible names) ───────────────────────────────────

def is_fortune_500(brand: str) -> bool:
    """
    Check if a brand matches any known brand (dataset or API).
    Exact match first, then partial / substring, then word-level.
    """
    return is_known_brand(brand)


def is_known_brand(brand: str) -> bool:
    if not brand:
        return False
    query = brand.lower().strip()
    if query in _ALL_NORM:
        return True
    for name in _ALL_LOWER:
        if query in name or name in query:
            return True
    query_words = set(query.split())
    for name in _ALL_LOWER:
        name_words = set(name.split())
        if query_words and query_words.issubset(name_words):
            return True
    return False


def get_matched_name(brand: str) -> str | None:
    """Return canonical brand name from registry, or None."""
    if not brand:
        return None
    query = brand.lower().strip()
    for name, norm in zip(ALL_BRANDS, _ALL_LOWER):
        if query == norm or query in norm or norm in query:
            return name
    return None


def get_brand_category(brand: str) -> str:
    """Return the LogoDet-3K category for a brand, or empty string."""
    if not brand:
        return ""
    return _CATEGORY_MAP.get(brand.lower().strip(), "")


def get_brand_source(brand: str) -> str:
    """Return 'dataset', 'api', or None."""
    if not brand:
        return None
    query = brand.lower().strip()
    for b in ALL_BRANDS_META:
        n = b["name"].lower().strip()
        if query == n or query in n or n in query:
            return b["source"]
    return None


def get_all_brands() -> list[dict]:
    """
    Return all brands with source and category for the frontend autocomplete.
    Each entry: { 'name': str, 'source': 'dataset' | 'api', 'category': str }
    """
    return ALL_BRANDS_META
