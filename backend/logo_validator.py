"""
logo_validator.py — Lightweight logo image validator.

PURPOSE
-------
Prevent false positives by ensuring that:
1. Any IMAGE used as a REFERENCE must actually look like a logo
   (not a building photo, person photo, or random scene).
2. Candidate images from the API must pass a quick relevance filter
   before being fed into the full CV pipeline.

STRATEGIES (no ML model needed — pure heuristics that run in <50ms/image)
----------------------------------------------------------------------
A. Aspect ratio check    – logos are usually near-square or standard wide
B. Border uniformity     – logos typically have a clean/white/transparent border
C. Color simplicity      – logos use few dominant colours (k-means cluster count)
D. Edge density          – logos have clear, well-defined edges (not complex scenes)
E. Largest-object ratio  – the foreground of a logo fills a healthy fraction of the image
F. Filename / URL check  – fast keyword gate before loading pixels at all
"""

import re
import io
import cv2
import numpy as np
import requests
from PIL import Image

_HEADERS = {"User-Agent": "LogoValidator/1.0"}

# ── URL-level keyword gate ────────────────────────────────────────────────────

_LOGO_POSITIVE_KEYWORDS = [
    "logo", "brand", "icon", "emblem", "symbol", "trademark",
    "svg", "logotype", "wordmark", "monogram",
]

_NON_LOGO_KEYWORDS = [
    "building", "store", "storefront", "facade", "street",
    "person", "people", "crowd", "employee", "staff",
    "product", "food", "drink", "meal", "restaurant", "dish",
    "factory", "warehouse", "campus", "office_interior",
    "event", "ceremony", "conference", "expo",
    "landscape", "nature", "sky", "mountain", "forest",
]


def url_looks_like_logo(url: str, caption: str = "") -> tuple[bool, str]:
    """
    Quick URL + caption keyword filter.
    Returns (passes, reason).
    """
    combined = (url + " " + caption).lower()
    combined_clean = re.sub(r"[^a-z0-9 ]", " ", combined)

    has_positive = any(kw in combined_clean for kw in _LOGO_POSITIVE_KEYWORDS)
    has_negative = any(kw in combined_clean for kw in _NON_LOGO_KEYWORDS)

    if has_negative and not has_positive:
        return False, f"URL/caption contains non-logo keyword"

    return True, "URL OK"


# ── Image-level heuristic checks ─────────────────────────────────────────────

def _load_image(url_or_bytes, timeout=8):
    """Load image from URL or bytes, return (numpy BGR, PIL Image) or (None, None)."""
    try:
        if isinstance(url_or_bytes, (bytes, bytearray)):
            data = url_or_bytes
        else:
            # Local dataset shortcut
            if "127.0.0.1:5000/dataset/" in url_or_bytes or "localhost:5000/dataset/" in url_or_bytes:
                import os
                parts = url_or_bytes.split("/dataset/")
                if len(parts) > 1:
                    dataset_base = os.path.abspath(
                        os.path.join(os.path.dirname(__file__), "..", "LogoDet-3K"))
                    file_path = os.path.join(dataset_base, parts[1].replace("/", os.sep))
                    if os.path.exists(file_path):
                        bgr = cv2.imread(file_path)
                        if bgr is not None:
                            pil = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
                            return bgr, pil
            r = requests.get(url_or_bytes, timeout=timeout, headers=_HEADERS)
            if r.status_code != 200 or len(r.content) < 500:
                return None, None
            data = r.content

        pil = Image.open(io.BytesIO(data)).convert("RGBA")
        bgr = cv2.cvtColor(np.array(pil.convert("RGB")), cv2.COLOR_RGB2BGR)
        return bgr, pil
    except Exception:
        return None, None


def _aspect_ratio_ok(bgr) -> tuple[bool, float]:
    """Logos are rarely taller than 4x their width, or wider than 6x their height."""
    h, w = bgr.shape[:2]
    if h == 0 or w == 0:
        return False, 0.0
    ar = w / h
    ok = 0.15 <= ar <= 6.5
    return ok, ar


def _transparency_ratio(pil_img) -> float:
    """
    Fraction of pixels that are transparent/near-transparent.
    Logos on transparent backgrounds score high here (good sign).
    Complex photos almost never have transparency.
    """
    try:
        if pil_img.mode != "RGBA":
            return 0.0
        arr = np.array(pil_img)
        alpha = arr[:, :, 3]
        transparent = np.sum(alpha < 30)
        total = alpha.size
        return float(transparent) / total if total > 0 else 0.0
    except Exception:
        return 0.0


def _color_simplicity(bgr, k=8) -> float:
    """
    Run k-means and return the fraction of pixels in the top-3 colours.
    Logos tend to be colour-simple (score > 0.60).
    Complex photos score lower.
    """
    try:
        small = cv2.resize(bgr, (64, 64))
        px = np.float32(small.reshape(-1, 3))
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
        _, labels, _ = cv2.kmeans(px, k, None, criteria, 3, cv2.KMEANS_RANDOM_CENTERS)
        counts = np.bincount(labels.flatten(), minlength=k)
        total = counts.sum()
        top3 = np.sort(counts)[::-1][:3].sum()
        return float(top3) / total if total > 0 else 0.0
    except Exception:
        return 0.5  # neutral on failure


def _background_uniformity(bgr) -> float:
    """
    Check how uniform the border pixels are.
    Logos on clean/solid backgrounds score high.
    Photos of stores/scenes score low.
    Returns score 0..1 (higher = more uniform border).
    """
    try:
        h, w = bgr.shape[:2]
        if h < 20 or w < 20:
            return 0.5
        border_size = max(3, min(h, w) // 10)

        top    = bgr[:border_size, :].reshape(-1, 3)
        bottom = bgr[h-border_size:, :].reshape(-1, 3)
        left   = bgr[:, :border_size].reshape(-1, 3)
        right  = bgr[:, w-border_size:].reshape(-1, 3)
        border = np.vstack([top, bottom, left, right]).astype(np.float32)

        # Standard deviation across channels — low = uniform colour
        std = np.std(border, axis=0).mean()
        # Map std 0..80 → score 1..0
        score = max(0.0, 1.0 - std / 80.0)
        return score
    except Exception:
        return 0.5


def _edge_density(bgr) -> float:
    """
    Ratio of edge pixels to total pixels.
    Logos have clean edges (moderate density ~0.05-0.25).
    Complex photos have very high density (>0.35).
    Returns clamped score 0..1 where higher = MORE edges (complex).
    """
    try:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (128, 128))
        edges = cv2.Canny(small, 50, 150)
        density = float(np.count_nonzero(edges)) / edges.size
        return density
    except Exception:
        return 0.5


def _foreground_ratio(bgr, pil_img) -> float:
    """
    Estimate how much of the image is 'foreground' (non-background).
    For logos the foreground object should cover 10%-90% of image.
    For photos, this heuristic is less reliable so we use it gently.
    """
    try:
        # Use alpha channel if available
        if pil_img.mode == "RGBA":
            arr = np.array(pil_img)
            alpha = arr[:, :, 3]
            fg = np.sum(alpha > 50)
            total = alpha.size
            return float(fg) / total if total > 0 else 0.5

        # Fallback: GrabCut-free approach using colour distance from corners
        h, w = bgr.shape[:2]
        corners = np.array([
            bgr[0, 0], bgr[0, w-1], bgr[h-1, 0], bgr[h-1, w-1]
        ], dtype=np.float32)
        bg_color = corners.mean(axis=0)
        img_f = bgr.astype(np.float32)
        dist = np.sqrt(np.sum((img_f - bg_color) ** 2, axis=2))
        fg = np.sum(dist > 30)
        total = dist.size
        return float(fg) / total if total > 0 else 0.5
    except Exception:
        return 0.5


# ── Main validator ────────────────────────────────────────────────────────────

def is_logo_image(
    url_or_bgr,
    pil_img=None,
    caption: str = "",
    strict: bool = False,
) -> tuple[bool, float, str]:
    """
    Determine if an image is actually a logo (not a scene/photo/person/etc.).

    Parameters
    ----------
    url_or_bgr : str URL or numpy BGR array
    pil_img    : PIL Image (optional, used for transparency check)
    caption    : caption/title string for keyword check
    strict     : if True, apply tighter thresholds (for reference selection)

    Returns
    -------
    (is_logo: bool, score: float 0-1, reason: str)
    """
    # ── Step 1: Load image if URL given ──────────────────────────────────────
    if isinstance(url_or_bgr, str):
        url = url_or_bgr
        # Fast URL keyword gate
        passes_url, url_reason = url_looks_like_logo(url, caption)
        if not passes_url:
            return False, 0.0, url_reason

        bgr, pil_img = _load_image(url)
        if bgr is None:
            return False, 0.0, "Image load failed"
    else:
        bgr = url_or_bgr
        url = ""
        if bgr is None:
            return False, 0.0, "Null image"

    # ── Step 2: Run heuristics ────────────────────────────────────────────────
    h, w = bgr.shape[:2]

    # A. Aspect ratio
    ar_ok, ar = _aspect_ratio_ok(bgr)
    if not ar_ok:
        return False, 0.0, f"Bad aspect ratio ({ar:.2f})"

    # B. Transparency (bonus for transparent background logos)
    transp = _transparency_ratio(pil_img) if pil_img else 0.0

    # C. Color simplicity
    color_simp = _color_simplicity(bgr)

    # D. Edge density (complex photos have dense edges)
    edge_dens = _edge_density(bgr)

    # E. Background uniformity
    bg_unif = _background_uniformity(bgr)

    # F. Foreground ratio
    fg_ratio = _foreground_ratio(bgr, pil_img)

    # ── Scoring ───────────────────────────────────────────────────────────────
    # Weighted combination — tuned to separate logos from photos
    score = (
        color_simp  * 0.30 +   # Logos = colour-simple
        bg_unif     * 0.25 +   # Logos = clean border
        transp      * 0.15 +   # Transparent BG = strong logo signal
        (1.0 - min(edge_dens / 0.4, 1.0)) * 0.20 +  # Low edge density = less complex
        (0.1 if 0.08 <= fg_ratio <= 0.92 else 0.0) * 0.10  # Reasonable fg coverage
    )
    score = round(min(1.0, max(0.0, score)), 3)

    # ── Thresholds ────────────────────────────────────────────────────────────
    # Transparent PNGs are almost always logos → fast-accept
    if transp > 0.25:
        return True, max(score, 0.70), "Transparent background -> likely logo"

    # Very complex images (high edge density) → fast-reject
    if edge_dens > 0.38 and color_simp < 0.45:
        return False, score, f"Too complex (edge={edge_dens:.2f}, simp={color_simp:.2f})"

    threshold = 0.42 if strict else 0.35
    if score >= threshold:
        return True, score, f"Score={score:.2f} (simp={color_simp:.2f} bg={bg_unif:.2f} edge={edge_dens:.2f})"
    else:
        return False, score, f"Score too low ({score:.2f})"


def validate_reference_logo(url: str, caption: str = "") -> tuple[bool, float, str]:
    """
    Strict validation for REFERENCE logos used in CV comparison.
    These must reliably be actual logo images.
    """
    return is_logo_image(url, caption=caption, strict=True)


def filter_candidate_images(images: list, brand: str = "") -> list:
    """
    Pre-filter a list of candidate image dicts, removing images that clearly
    are not logos or brand-related images.

    Each dict must have at minimum: {"url": "...", "source": "...", "caption": "..."}

    Returns filtered list (preserves order, trusted sources always pass).
    """
    TRUSTED_SOURCES = {"Clearbit", "LogoDet-3K Dataset", "Fortune 500 Cache"}

    filtered = []
    for img in images:
        source = img.get("source", "")
        url = img.get("url", "")
        caption = img.get("caption", "")

        # Always pass trusted sources — Clearbit and local dataset are guaranteed logos
        if source in TRUSTED_SOURCES:
            filtered.append(img)
            continue

        # For Wikipedia thumbnails / web images: apply URL gate only (fast)
        passes, reason = url_looks_like_logo(url, caption)
        if passes:
            filtered.append(img)
        else:
            print(f"[filter] Rejected {source} image: {url[:80]} — {reason}")

    return filtered


def select_best_reference_logos(reference_urls: list, brand: str = "") -> list:
    """
    From a list of candidate reference URLs, validate each and return only
    those that look like actual logos.

    Falls back to the full list if NONE pass (to avoid breaking the pipeline).
    Returns list of (url, bgr, pil) tuples for valid logos.
    """
    import concurrent.futures

    def validate_one(url):
        is_logo, score, reason = validate_reference_logo(url)
        print(f"[ref_validate] {url[:70]} -> {'[V] LOGO' if is_logo else '[X] SKIP'} ({score:.2f}) {reason}")
        if is_logo:
            bgr, pil = _load_image(url)
            if bgr is not None:
                return (url, bgr, pil, score)
        return None

    valid_refs = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        futures = {ex.submit(validate_one, url): url for url in reference_urls}
        for fut in concurrent.futures.as_completed(futures):
            result = fut.result()
            if result:
                valid_refs.append(result)

    # Sort by score descending
    valid_refs.sort(key=lambda x: x[3], reverse=True)

    if not valid_refs:
        print("[ref_validate] WARNING: No URLs passed logo validation — loading all as fallback")
        # Fallback: load all URLs without validation
        fallback = []
        for url in reference_urls:
            bgr, pil = _load_image(url)
            if bgr is not None:
                fallback.append((url, bgr, pil, 0.0))
        return fallback

    return valid_refs
