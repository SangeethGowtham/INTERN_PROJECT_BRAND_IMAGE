"""
cv_processor.py — Brand logo verification via pure image processing.

Algorithm weights (upload / strict mode):
  pHash similarity        12%
  SIFT + RANSAC           15%
  Template matching       20%
  ORB matching            10%
  Color histogram         10%
  Shape (Hu Moments)      10%
  OCR text                 8%
  ML / CLIP               15%

Search mode uses fast=True which skips ORB + shape on strong early signals.
"""

import io, re, cv2, numpy as np, requests, os, base64, threading
from PIL import Image

# ── In-memory image cache (LRU-style, thread-safe) ───────────────────────────
_IMG_CACHE: dict = {}
_IMG_CACHE_LOCK  = threading.Lock()
_IMG_CACHE_MAX   = 300      # slightly larger – avoids eviction churn
_IMG_CACHE_ORDER: list = []  # tracks insertion order for LRU eviction

def _cache_get(url: str):
    with _IMG_CACHE_LOCK:
        return _IMG_CACHE.get(url)

def _cache_put(url: str, bgr):
    with _IMG_CACHE_LOCK:
        if url in _IMG_CACHE:
            return  # already stored
        if len(_IMG_CACHE) >= _IMG_CACHE_MAX:
            # Evict oldest 20% (LRU-ish)
            evict_n = max(1, _IMG_CACHE_MAX // 5)
            for k in _IMG_CACHE_ORDER[:evict_n]:
                _IMG_CACHE.pop(k, None)
            del _IMG_CACHE_ORDER[:evict_n]
        _IMG_CACHE[url] = bgr
        _IMG_CACHE_ORDER.append(url)

try:
    import imagehash
    _IMAGEHASH_OK = True
except ImportError:
    _IMAGEHASH_OK = False

# ── OCR lazy init ─────────────────────────────────────────────────────────────
_OCR_ENGINE     = None
_EASYOCR_READER = None

def _init_ocr():
    global _OCR_ENGINE, _EASYOCR_READER
    if _OCR_ENGINE is not None:
        return
    try:
        import easyocr
        _EASYOCR_READER = easyocr.Reader(['en'], gpu=False, verbose=False)
        _OCR_ENGINE = "easyocr"
        return
    except ImportError:
        pass
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        _OCR_ENGINE = "pytesseract"
        return
    except Exception:
        pass
    _OCR_ENGINE = "none"

# ── CLIP lazy init ────────────────────────────────────────────────────────────
_CLIP_PIPELINE = None
_CLIP_LOCK     = threading.Lock()

def _init_clip():
    global _CLIP_PIPELINE
    if _CLIP_PIPELINE is not None:
        return
    with _CLIP_LOCK:
        if _CLIP_PIPELINE is not None:
            return
        try:
            from transformers import pipeline
            import logging
            logging.getLogger("transformers").setLevel(logging.ERROR)
            print("[CLIP] Loading model…")
            _CLIP_PIPELINE = pipeline(
                "zero-shot-image-classification",
                model="openai/clip-vit-base-patch32",
                device="cpu",
            )
            print("[CLIP] Ready.")
        except Exception as e:
            print(f"[CLIP] Failed to load: {e}")

def _ml_score(cand_pil, brand_name: str) -> float:
    _init_clip()
    if _CLIP_PIPELINE is None or cand_pil is None or not brand_name:
        return 0.0
    try:
        labels = [f"logo of {brand_name}", f"photo of {brand_name}", "not a logo", "random image"]
        result = _CLIP_PIPELINE(images=cand_pil, candidate_labels=labels)
        for res in result:
            if res["label"] == f"logo of {brand_name}":
                return float(res["score"])
    except Exception as e:
        print(f"[CLIP] score error: {e}")
    return 0.0

# ── Text helpers ──────────────────────────────────────────────────────────────

def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", t.lower())

def _brand_in_texts(brand: str, texts: list) -> bool:
    bn = _norm(brand)
    if not bn:
        return False
    parts = [_norm(p) for p in brand.split() if len(_norm(p)) >= 3]
    for t in texts:
        tn = _norm(t)
        if not tn:
            continue
        if bn in tn:
            return True
        if len(tn) >= 4 and tn in bn:
            return True
        if any(p in tn for p in parts):
            return True
    return False

# ── Image helpers ─────────────────────────────────────────────────────────────

_DATASET_BASE  = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "LogoDet-3K"))
_FORTUNE_BASE  = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "datasets", "fortune500_logos"))

_HTTP_SESSION = requests.Session()
_HTTP_SESSION.headers.update({"User-Agent": "LogoBot/2.0"})


def fetch_image_as_numpy(url: str, timeout: int = 8):
    """Download (or read from disk) and return a BGR numpy array, or None."""
    if not url:
        return None

    cached = _cache_get(url)
    if cached is not None:
        return cached

    result = None

    # ── 1. Local dataset shortcut (avoids HTTP round-trip to self) ───────────
    if "127.0.0.1:5000/dataset/" in url or "localhost:5000/dataset/" in url:
        try:
            rel = url.split("/dataset/", 1)[1]
            path = os.path.join(_DATASET_BASE, rel.replace("/", os.sep))
            if os.path.exists(path):
                result = cv2.imread(path)
        except Exception:
            pass

    # ── 2. Local fortune500 cache shortcut ───────────────────────────────────
    if result is None and ("127.0.0.1:5000/fortune500/" in url or "localhost:5000/fortune500/" in url):
        try:
            rel = url.split("/fortune500/", 1)[1]
            path = os.path.join(_FORTUNE_BASE, rel.replace("/", os.sep))
            if os.path.exists(path):
                result = cv2.imread(path)
        except Exception:
            pass

    # ── 3. Network fetch (shared session — reuses TCP connections) ───────────
    if result is None:
        try:
            r = _HTTP_SESSION.get(url, timeout=timeout)
            if r.status_code == 200 and len(r.content) > 500:
                img = Image.open(io.BytesIO(r.content)).convert("RGB")
                result = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        except Exception:
            pass

    if result is not None:
        _cache_put(url, result)
    return result


def fetch_pil(url: str, timeout: int = 8):
    """Return a PIL Image or None. Reuses cached BGR if available."""
    cached = _cache_get(url)
    if cached is not None:
        return Image.fromarray(cv2.cvtColor(cached, cv2.COLOR_BGR2RGB))
    try:
        r = _HTTP_SESSION.get(url, timeout=timeout)
        if r.status_code == 200 and len(r.content) > 500:
            return Image.open(io.BytesIO(r.content)).convert("RGB")
    except Exception:
        pass
    return None


def extract_colors(img_bgr, k: int = 5) -> list:
    if img_bgr is None:
        return []
    try:
        small = cv2.resize(img_bgr, (100, 100)) if max(img_bgr.shape[:2]) > 100 else img_bgr
        px = np.float32(cv2.cvtColor(small, cv2.COLOR_BGR2RGB).reshape(-1, 3))
        _, labels, centers = cv2.kmeans(
            px, k, None,
            (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 60, 0.5),
            5, cv2.KMEANS_RANDOM_CENTERS,
        )
        centers = np.uint8(centers)
        order   = np.argsort(np.bincount(labels.flatten()))[::-1]
        return ["#{:02x}{:02x}{:02x}".format(*map(int, centers[i])) for i in order]
    except Exception:
        return []


def compute_phash(url: str):
    if not _IMAGEHASH_OK:
        return None
    try:
        cached = _cache_get(url)
        if cached is not None:
            pil = Image.fromarray(cv2.cvtColor(cached, cv2.COLOR_BGR2RGB))
        else:
            r = _HTTP_SESSION.get(url, timeout=8)
            if r.status_code != 200:
                return None
            pil = Image.open(io.BytesIO(r.content))
        return str(imagehash.phash(pil))
    except Exception:
        pass
    return None

# ── Resize helpers ────────────────────────────────────────────────────────────

def _resize(img, max_dim: int):
    h, w = img.shape[:2]
    if max(h, w) <= max_dim:
        return img
    s = max_dim / max(h, w)
    return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)

def _ensure_min(img, mn: int = 64):
    h, w = img.shape[:2]
    if min(h, w) >= mn:
        return img
    s = mn / min(h, w)
    return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)

# ── Strategy 1: pHash (12%) ───────────────────────────────────────────────────

def _phash_score(logo_pil, cand_pil):
    if not _IMAGEHASH_OK or logo_pil is None or cand_pil is None:
        return 0.0, False
    try:
        h1   = imagehash.phash(logo_pil)
        h2   = imagehash.phash(cand_pil)
        dist = abs(h1 - h2)
        # Also try dhash for complementary signal
        d1   = imagehash.dhash(logo_pil)
        d2   = imagehash.dhash(cand_pil)
        ddist = abs(d1 - d2)
        best_dist = min(dist, ddist)
        score = max(0.0, 1.0 - best_dist / 38.0)
        return score, best_dist <= 30
    except Exception:
        return 0.0, False

# ── Strategy 2: Robust SIFT + RANSAC (15%) ───────────────────────────────────

def _is_sane_homography(M, logo_w: int, logo_h: int, cand_w: int, cand_h: int) -> bool:
    if M is None:
        return False
    try:
        det = M[0, 0] * M[1, 1] - M[0, 1] * M[1, 0]
        if det <= 0:
            return False
        pts = np.float32([[0, 0], [0, logo_h], [logo_w, logo_h], [logo_w, 0]]).reshape(-1, 1, 2)
        dst = cv2.perspectiveTransform(pts, M)
        if not cv2.isContourConvex(dst.astype(np.int32)):
            return False
        area     = cv2.contourArea(dst)
        cand_area = cand_w * cand_h
        if area < 200 or area > cand_area * 2.0:
            return False
        x, y, w, h = cv2.boundingRect(dst)
        if h == 0 or w == 0:
            return False
        ar      = w / float(h)
        logo_ar = logo_w / float(logo_h)
        if ar < 0.08 * logo_ar or ar > 12.0 * logo_ar:
            return False
        return True
    except Exception:
        return False


# ── Shared FLANN matcher (created once per process) ───────────────────────────
_FLANN_INDEX = dict(algorithm=1, trees=5)
_FLANN_SEARCH = dict(checks=80)

def _make_flann():
    return cv2.FlannBasedMatcher(_FLANN_INDEX, _FLANN_SEARCH)


def _sift_score(logo_gray, cand_gray):
    """
    Returns (n_ransac_inliers: int, is_match: bool).
    Uses a single well-tuned SIFT config for speed.
    Sharpening variant is only applied if the base run doesn't find enough matches.
    """
    sift = cv2.SIFT_create(nfeatures=2000, contrastThreshold=0.03, edgeThreshold=12)

    def _run(lg, cg):
        kp1, d1 = sift.detectAndCompute(lg, None)
        kp2, d2 = sift.detectAndCompute(cg, None)
        if d1 is None or d2 is None or len(d1) < 4 or len(d2) < 4:
            return 0
        try:
            flann = _make_flann()
            raw   = flann.knnMatch(d1, d2, k=2)
        except Exception:
            bf  = cv2.BFMatcher(cv2.NORM_L2)
            raw = bf.knnMatch(d1, d2, k=2)
        good = [m for pair in raw if len(pair) == 2 for m, n in [pair] if m.distance < 0.75 * n.distance]
        if len(good) < 4:
            return 0
        sp = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dp = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
        M, mask = cv2.findHomography(sp, dp, cv2.RANSAC, 5.0)
        if mask is None:
            return 0
        inliers = int(mask.sum())
        if inliers >= 7 and _is_sane_homography(M, lg.shape[1], lg.shape[0], cg.shape[1], cg.shape[0]):
            return inliers
        return inliers  # still return count, sanity check may fail

    # Base run
    best = _run(logo_gray, cand_gray)
    if best >= 7:
        return best, True

    # Sharpening variant — only if base didn't succeed
    def _sharpen(img):
        blur  = cv2.GaussianBlur(img, (0, 0), 3)
        sharp = cv2.addWeighted(img, 1.5, blur, -0.5, 0)
        return np.clip(sharp, 0, 255).astype(np.uint8)

    best2 = _run(_sharpen(logo_gray), _sharpen(cand_gray))
    best  = max(best, best2)
    return best, best >= 7

# ── Strategy 3: Multi-scale Template Matching (20%) ──────────────────────────

def _template_score(logo_raw, cand_raw):
    try:
        h_l, w_l = logo_raw.shape[:2]
        h_c, w_c = cand_raw.shape[:2]
        logo_n   = cv2.normalize(logo_raw, None, 0, 255, cv2.NORM_MINMAX)
        cand_n   = cv2.normalize(cand_raw, None, 0, 255, cv2.NORM_MINMAX)
        # Gaussian blur to suppress noise before edge detection
        logo_blur = cv2.GaussianBlur(logo_n, (5, 5), 0)
        cand_blur = cv2.GaussianBlur(cand_n, (5, 5), 0)
        logo_e   = cv2.Canny(logo_blur, 30, 100)
        cand_e   = cv2.Canny(cand_blur, 30, 100)
        best     = 0.0
        # 6 scales — covers tiny logos to full-frame
        for s in [0.12, 0.20, 0.35, 0.55, 0.80, 1.10]:
            nw = int(w_l * s)
            nh = int(h_l * s)
            if nw < 10 or nh < 10 or nw > w_c or nh > h_c:
                continue
            t_n = cv2.resize(logo_n, (nw, nh), interpolation=cv2.INTER_AREA)
            t_e = cv2.resize(logo_e, (nw, nh), interpolation=cv2.INTER_AREA)
            try:
                res  = cv2.matchTemplate(cand_n, t_n, cv2.TM_CCOEFF_NORMED)
                best = max(best, float(cv2.minMaxLoc(res)[1]))
            except Exception:
                pass
            try:
                if t_e.sum() > 0:
                    res_e = cv2.matchTemplate(cand_e, t_e, cv2.TM_CCOEFF_NORMED)
                    best  = max(best, float(cv2.minMaxLoc(res_e)[1]) * 0.92)
            except Exception:
                pass
        return best, best >= 0.15
    except Exception:
        return 0.0, False

# ── Strategy 4: ORB (10%) ─────────────────────────────────────────────────────

def _orb_score(logo_gray, cand_gray):
    try:
        orb = cv2.ORB_create(nfeatures=1200, scaleFactor=1.2, nlevels=8)
        kp1, d1 = orb.detectAndCompute(logo_gray, None)
        kp2, d2 = orb.detectAndCompute(cand_gray, None)
        if d1 is None or d2 is None or len(d1) < 4 or len(d2) < 4:
            return 0, False
        bf   = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
        raw  = bf.knnMatch(d1, d2, k=2)
        good = sum(1 for pair in raw if len(pair) == 2
                   for m, n in [pair] if m.distance < 0.75 * n.distance)
        return good, good >= 5
    except Exception:
        return 0, False

# ── Strategy 5: Shape / Hu Moments (10%) ─────────────────────────────────────

def _shape_score(logo_raw, cand_raw) -> float:
    try:
        # Gaussian blur before Canny to suppress noise and improve contour quality
        logo_blur  = cv2.GaussianBlur(logo_raw, (5, 5), 0)
        cand_blur  = cv2.GaussianBlur(cand_raw, (5, 5), 0)
        logo_edges = cv2.Canny(logo_blur, 30, 100)
        cand_edges = cv2.Canny(cand_blur, 30, 100)
        cnts_logo, _ = cv2.findContours(logo_edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cnts_cand, _ = cv2.findContours(cand_edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts_logo or not cnts_cand:
            return 0.0
        best_cnt = max(cnts_logo, key=cv2.contourArea)
        if cv2.contourArea(best_cnt) < 50:
            return 0.0
        best_match = 1.0
        for c in cnts_cand:
            if cv2.contourArea(c) > 50:
                m = cv2.matchShapes(best_cnt, c, cv2.CONTOURS_MATCH_I1, 0.0)
                best_match = min(best_match, m)
        return max(0.0, 1.0 - (best_match * 3.33))
    except Exception:
        return 0.0

# ── Strategy 6: Color Histogram (10%) ─────────────────────────────────────────

def _color_score(logo_bgr, cand_bgr) -> float:
    try:
        hsv_logo = cv2.cvtColor(logo_bgr, cv2.COLOR_BGR2HSV)
        hsv_cand = cv2.cvtColor(cand_bgr, cv2.COLOR_BGR2HSV)
        h_logo   = cv2.calcHist([hsv_logo], [0, 1], None, [18, 12], [0, 180, 0, 256])
        h_cand   = cv2.calcHist([hsv_cand], [0, 1], None, [18, 12], [0, 180, 0, 256])
        cv2.normalize(h_logo, h_logo, 0, 1, cv2.NORM_MINMAX)
        cv2.normalize(h_cand, h_cand, 0, 1, cv2.NORM_MINMAX)
        score = cv2.compareHist(h_logo, h_cand, cv2.HISTCMP_CORREL)
        return max(0.0, float(score))
    except Exception:
        return 0.0

# ── OCR ───────────────────────────────────────────────────────────────────────

def _ocr_score(img_bgr, brand_name: str):
    _init_ocr()
    if _OCR_ENGINE == "none" or not brand_name:
        return False, []
    detected = []
    try:
        if _OCR_ENGINE == "easyocr" and _EASYOCR_READER:
            for _, text, conf in _EASYOCR_READER.readtext(img_bgr, detail=1):
                if conf >= 0.20 and text.strip():
                    detected.append(text.strip())
        elif _OCR_ENGINE == "pytesseract":
            import pytesseract
            text     = pytesseract.image_to_string(
                cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB), config="--psm 11")
            detected = [l.strip() for l in text.split("\n") if l.strip()]
    except Exception as e:
        print(f"[OCR] {e}")
    return _brand_in_texts(brand_name, detected), detected[:10]

# ── Single-reference core worker ─────────────────────────────────────────────

def _verify_one_ref(logo_bgr, logo_pil, candidate_bgr, cand_pil, brand_name: str, fast: bool = False) -> dict:
    logo_r = _ensure_min(_resize(logo_bgr, 500), 64)
    cand_r = _ensure_min(_resize(candidate_bgr, 700), 64)

    clahe      = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    logo_gray  = clahe.apply(cv2.cvtColor(logo_r, cv2.COLOR_BGR2GRAY))
    cand_gray  = clahe.apply(cv2.cvtColor(cand_r, cv2.COLOR_BGR2GRAY))
    logo_raw   = cv2.cvtColor(logo_r, cv2.COLOR_BGR2GRAY)
    cand_raw   = cv2.cvtColor(cand_r, cv2.COLOR_BGR2GRAY)

    ph_raw, _   = _phash_score(logo_pil, cand_pil)
    sift_raw, _ = _sift_score(logo_gray, cand_gray)
    tmpl_raw, _ = _template_score(logo_raw, cand_raw)

    # Early-exit: skip ORB + shape when a strong signal already found (saves ~35% time)
    if fast and (sift_raw >= 8 or tmpl_raw >= 0.55 or ph_raw >= 0.50):
        col_raw = _color_score(logo_r, cand_r)
        return {
            "ph_raw": float(ph_raw), "sift_raw": int(sift_raw),
            "tmpl_raw": float(tmpl_raw), "orb_raw": 0,
            "col_raw": float(col_raw), "shape_raw": 0.0,
        }

    orb_raw, _  = _orb_score(logo_gray, cand_gray)
    col_raw     = _color_score(logo_r, cand_r)
    shape_raw   = _shape_score(logo_raw, cand_raw)

    return {
        "ph_raw":    float(ph_raw),
        "sift_raw":  int(sift_raw),
        "tmpl_raw":  float(tmpl_raw),
        "orb_raw":   int(orb_raw),
        "col_raw":   float(col_raw),
        "shape_raw": float(shape_raw),
    }

# ── SIFT visualization ────────────────────────────────────────────────────────

def generate_sift_visualization(logo_bgr, cand_bgr, return_stats: bool = False):
    """
    Returns a base64 JPEG side-by-side SIFT feature map.
    Always returns a value (falls back to plain side-by-side on error).
    """
    try:
        logo_r = _ensure_min(_resize(logo_bgr, 480), 64)
        cand_r = _ensure_min(_resize(cand_bgr, 640), 64)

        clahe     = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        logo_gray = clahe.apply(cv2.cvtColor(logo_r, cv2.COLOR_BGR2GRAY))
        cand_gray = clahe.apply(cv2.cvtColor(cand_r, cv2.COLOR_BGR2GRAY))

        sift = cv2.SIFT_create(nfeatures=3000, contrastThreshold=0.01, edgeThreshold=20, sigma=1.6)
        kp1, d1 = sift.detectAndCompute(logo_gray, None)
        kp2, d2 = sift.detectAndCompute(cand_gray, None)

        n_kp1 = len(kp1) if kp1 else 0
        n_kp2 = len(kp2) if kp2 else 0
        good  = []
        inliers = []

        if d1 is not None and d2 is not None and n_kp1 >= 2 and n_kp2 >= 2:
            try:
                flann = cv2.FlannBasedMatcher(dict(algorithm=1, trees=8), dict(checks=100))
                k     = min(2, min(n_kp1, n_kp2))
                raw   = flann.knnMatch(d1, d2, k=k)
            except Exception:
                bf  = cv2.BFMatcher(cv2.NORM_L2)
                raw = bf.knnMatch(d1, d2, k=min(2, min(n_kp1, n_kp2)))

            if raw and len(raw[0]) == 2:
                good = [m for m, n in raw if m.distance < 0.80 * n.distance]

            if len(good) >= 4:
                src_pts = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
                dst_pts = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
                M, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
                if mask is not None:
                    inlier_mask = mask.ravel().astype(bool)
                    inliers     = [m for m, ok in zip(good, inlier_mask) if ok]

        n_good    = len(good)
        n_inliers = len(inliers)

        # ── Draw ─────────────────────────────────────────────────────────────
        canvas = cv2.drawMatches(
            logo_r, kp1, cand_r, kp2, good, None,
            matchColor=(0, 200, 60), singlePointColor=(80, 80, 255),
            flags=cv2.DrawMatchesFlags_DEFAULT,
        )
        if inliers:
            canvas = cv2.drawMatches(
                logo_r, kp1, cand_r, kp2, inliers, canvas,
                matchColor=(0, 255, 255), singlePointColor=(0, 0, 0),
                flags=cv2.DrawMatchesFlags_DRAW_OVER_OUTIMG | cv2.DrawMatchesFlags_NOT_DRAW_SINGLE_POINTS,
            )

        # ── Stats overlay ─────────────────────────────────────────────────────
        h, w = canvas.shape[:2]
        overlay = canvas.copy()
        cv2.rectangle(overlay, (0, 0), (w, 70), (0, 0, 0), -1)
        canvas = cv2.addWeighted(overlay, 0.60, canvas, 0.40, 0)

        font_sm   = cv2.FONT_HERSHEY_SIMPLEX
        title_col = (100, 220, 255)
        line_col  = (220, 220, 220)

        cv2.putText(canvas, "SIFT FEATURE DESCRIPTOR VISUALIZATION",
                    (12, 22), font_sm, 0.52, title_col, 1, cv2.LINE_AA)
        cv2.putText(canvas,
                    f"Keypoints: REF={n_kp1}  QUERY={n_kp2}  |  "
                    f"Lowe-ratio matches: {n_good}  |  RANSAC inliers: {n_inliers}",
                    (12, 46), font_sm, 0.48, line_col, 1, cv2.LINE_AA)
        cv2.putText(canvas,
                    "● Green = good match   ● Yellow = RANSAC geometric inlier   ● Blue = unmatched keypoint",
                    (12, 64), font_sm, 0.38, (160, 160, 160), 1, cv2.LINE_AA)

        logo_w = logo_r.shape[1]
        lh     = canvas.shape[0]
        for x0, label in [(8, "REFERENCE LOGO"), (logo_w + 8, "UPLOADED IMAGE")]:
            cv2.putText(canvas, label, (x0, lh - 10), font_sm, 0.44, (200, 200, 200), 1, cv2.LINE_AA)
        cv2.line(canvas, (logo_w, 70), (logo_w, lh), (60, 60, 60), 1)

        _, buf = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 88])
        img_b64 = f"data:image/jpeg;base64,{base64.b64encode(buf).decode()}"
        stats   = {"kp_reference": n_kp1, "kp_query": n_kp2, "lowe_matches": n_good, "ransac_inliers": n_inliers}
        return (img_b64, stats) if return_stats else img_b64

    except Exception as e:
        print(f"[visualize_sift] {e}")
        try:
            logo_r = _ensure_min(_resize(logo_bgr, 480), 64)
            cand_r = _ensure_min(_resize(cand_bgr, 640), 64)
            max_h  = max(logo_r.shape[0], cand_r.shape[0])
            def _pad(img, h):
                if img.shape[0] < h:
                    return np.vstack([img, np.zeros((h - img.shape[0], img.shape[1], 3), np.uint8)])
                return img
            side = np.hstack([_pad(logo_r, max_h), _pad(cand_r, max_h)])
            _, buf = cv2.imencode(".jpg", side)
            img_b64 = f"data:image/jpeg;base64,{base64.b64encode(buf).decode()}"
            fallback = {"kp_reference": 0, "kp_query": 0, "lowe_matches": 0, "ransac_inliers": 0}
            return (img_b64, fallback) if return_stats else img_b64
        except Exception:
            return (None, None) if return_stats else None


def generate_canny_visualization(logo_bgr, cand_bgr):
    """Side-by-side Canny edge maps as base64 JPEG.
    Applies Gaussian blur before Canny to suppress noise for cleaner edges.
    """
    try:
        logo_r = _ensure_min(_resize(logo_bgr, 480), 64)
        cand_r = _ensure_min(_resize(cand_bgr, 640), 64)

        clahe     = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        logo_gray = clahe.apply(cv2.cvtColor(logo_r, cv2.COLOR_BGR2GRAY))
        cand_gray = clahe.apply(cv2.cvtColor(cand_r, cv2.COLOR_BGR2GRAY))

        # Gaussian blur to remove high-frequency noise before edge detection
        logo_blurred = cv2.GaussianBlur(logo_gray, (5, 5), 0)
        cand_blurred = cv2.GaussianBlur(cand_gray, (5, 5), 0)

        logo_edges = cv2.Canny(logo_blurred, 50, 150)
        cand_edges = cv2.Canny(cand_blurred, 50, 150)

        logo_e_bgr = cv2.cvtColor(logo_edges, cv2.COLOR_GRAY2BGR)
        cand_e_bgr = cv2.cvtColor(cand_edges, cv2.COLOR_GRAY2BGR)

        cv2.putText(logo_e_bgr, "LOGO EDGES",  (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 100), 2)
        cv2.putText(cand_e_bgr, "IMAGE EDGES", (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 100), 2)

        max_h = max(logo_e_bgr.shape[0], cand_e_bgr.shape[0])
        def _pad(img, h):
            if img.shape[0] < h:
                return np.vstack([img, np.zeros((h - img.shape[0], img.shape[1], 3), np.uint8)])
            return img

        canvas = np.hstack([_pad(logo_e_bgr, max_h), _pad(cand_e_bgr, max_h)])
        _, buf  = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return f"data:image/jpeg;base64,{base64.b64encode(buf).decode()}"
    except Exception as e:
        print(f"[canny_viz] {e}")
        return None

# ── Main verification entry point ─────────────────────────────────────────────

def verify_logo_presence(logo_bgr, candidate_bgr, brand_name: str = "",
                          logo_pil=None, cand_pil=None, extra_refs=None,
                          skip_ocr: bool = False, fast: bool = False, **kwargs):
    """
    Verify whether candidate_bgr contains the brand logo shown in logo_bgr.

    Returns: (is_match: bool, confidence: float, details: dict)

    skip_ocr=True  → skip EasyOCR (fast search mode)
    fast=True      → enable early-exit inside CV sub-strategies
    strict=True    → higher thresholds (upload mode), default True
    """
    strict = kwargs.get("strict", True)

    # --- Pre-define all output fields to avoid UnboundLocalError ---------------
    best_conf   = 0.0
    best_match  = False
    text_found  = False
    texts: list = []
    ocr_n       = 0.0
    best_details = {
        "phash_score": 0.0, "sift_score": 0, "orb_score": 0, "template_score": 0.0,
        "color_score": 0.0, "shape_score": 0.0, "ocr_score": 0.0, "ml_score": 0.0,
        "is_phash_match": False, "is_sift_match": False, "is_orb_match": False,
        "is_template_match": False, "is_shape_match": False, "text_detected": False,
        "logo_detected": False, "ocr_texts": [], "ph_dist": 99,
    }

    if logo_bgr is None or candidate_bgr is None:
        return False, 0.0, {"reason": "Image load failed"}

    try:
        if cand_pil is None:
            cand_pil = Image.fromarray(cv2.cvtColor(candidate_bgr, cv2.COLOR_BGR2RGB))

        # OCR — skip in search/fast mode
        if skip_ocr:
            text_found, texts = False, []
        else:
            text_found, texts = _ocr_score(candidate_bgr, brand_name)
        ocr_n = 1.0 if text_found else 0.0

        # CLIP ML score
        ml_score = _ml_score(cand_pil, brand_name)

        refs = [(logo_bgr, logo_pil)]
        if extra_refs:
            refs.extend(extra_refs)

        # --- Dynamic thresholds -----------------------------------------------
        conf_floor       = 0.38 if strict else 0.18   # more lenient for clean dataset logos
        tmpl_strong_gate = 0.78 if strict else 0.50   # cleaner logos have stronger template match

        for ref_bgr, ref_pil in refs:
            if ref_bgr is None:
                continue
            try:
                res = _verify_one_ref(ref_bgr, ref_pil, candidate_bgr, cand_pil, brand_name, fast=fast)

                ph_n    = max(0.0, res["ph_raw"])
                sift_n  = min(res["sift_raw"] / 10.0, 1.0)
                tmpl_n  = max(0.0, res["tmpl_raw"])
                orb_n   = min(res["orb_raw"] / 15.0, 1.0)
                col_n   = max(0.0, res["col_raw"])
                shape_n = max(0.0, res.get("shape_raw", 0.0))

                # Weighted score (must sum to 1.0)
                confidence = min(1.0,
                    ph_n    * 0.12 +
                    sift_n  * 0.15 +
                    tmpl_n  * 0.20 +
                    orb_n   * 0.10 +
                    col_n   * 0.10 +
                    shape_n * 0.10 +
                    ocr_n   * 0.08 +
                    ml_score * 0.15
                )

                ph_dist     = int((1 - res["ph_raw"]) * 40) if res["ph_raw"] > 0 else 99
                is_ph       = ph_dist <= 22
                is_s        = res["sift_raw"] >= (10 if strict else 5)   # lower bar for clean logos
                is_s_strong = res["sift_raw"] >= (7  if strict else 4)
                is_t        = res["tmpl_raw"] >= (0.55 if strict else 0.35)
                is_t_strong = res["tmpl_raw"] >= tmpl_strong_gate
                is_o        = res["orb_raw"]  >= (12 if strict else 6)
                is_sh       = shape_n >= 0.65
                is_c        = col_n   >= 0.45

                color_gate  = True if not strict else (col_n >= 0.22)   # skip color gate for trusted dataset
                strong_signals = sum([is_s, is_t, is_sh, is_c, is_o])

                is_match = (
                    is_ph or
                    text_found or
                    ml_score >= 0.85 or
                    (color_gate and (
                        confidence >= conf_floor or
                        is_t_strong or
                        is_s_strong or
                        strong_signals >= (3 if strict else 2) or
                        (is_s and is_t) or
                        (is_s and is_sh)
                    ))
                )

                if confidence > best_conf or (is_match and not best_match):
                    best_conf  = confidence
                    best_match = is_match
                    best_details = {
                        "phash_score":       round(res["ph_raw"], 3),
                        "sift_score":        res["sift_raw"],
                        "orb_score":         res["orb_raw"],
                        "template_score":    round(res["tmpl_raw"], 3),
                        "color_score":       round(res["col_raw"], 3),
                        "shape_score":       round(shape_n, 3),
                        "ocr_score":         round(ocr_n, 3),
                        "ml_score":          round(ml_score, 3),
                        "is_phash_match":    bool(is_ph),
                        "is_sift_match":     bool(is_s),
                        "is_orb_match":      bool(is_o),
                        "is_template_match": bool(is_t),
                        "is_shape_match":    bool(is_sh),
                        "is_ml_match":       bool(ml_score >= 0.85),
                        "text_detected":     bool(text_found),
                        "logo_detected":     bool(is_ph or is_s or is_t or is_o or is_sh or ml_score >= 0.85),
                        "ocr_texts":         texts,
                        "ph_dist":           ph_dist,
                    }

            except Exception as e:
                print(f"[_verify_one_ref] {e}")
                continue

        # --- Result formatting ------------------------------------------------
        methods = [k for k, flag in [
            ("phash",    best_details.get("is_phash_match")),
            ("sift",     best_details.get("is_sift_match")),
            ("orb",      best_details.get("is_orb_match")),
            ("template", best_details.get("is_template_match")),
            ("ocr",      best_details.get("text_detected")),
            ("ml_clip",  best_details.get("is_ml_match")),
        ] if flag]

        signals = []
        if best_details.get("is_phash_match"):    signals.append(f"pHash(d={best_details['ph_dist']})")
        if best_details.get("is_sift_match"):     signals.append(f"SIFT({best_details['sift_score']})")
        if best_details.get("is_template_match"): signals.append(f"TPL({best_details['template_score']:.2f})")
        if best_details.get("is_orb_match"):      signals.append(f"ORB({best_details['orb_score']})")
        if best_details.get("text_detected"):     signals.append("OCR")
        if best_details.get("is_ml_match"):       signals.append(f"ML({best_details['ml_score']:.2f})")

        reason = (
            "Logo verified: " + ", ".join(signals)
            if (best_match and signals)
            else f"{'Verified' if best_match else 'Rejected'}: conf={best_conf:.2f}"
        )
        best_details["matched_method"] = methods
        best_details["reason"]         = reason

        return best_match, round(float(best_conf), 3), best_details

    except Exception as e:
        print(f"[verify_logo_presence] {e}")
        return False, 0.0, {"reason": f"Error: {e}"}
