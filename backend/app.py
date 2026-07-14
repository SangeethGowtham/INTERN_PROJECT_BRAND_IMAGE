from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
import concurrent.futures
import os
import time
import threading
import hashlib
import cv2
import numpy as np
from PIL import Image

from logo_fetcher import (
    correct_brand_name, fetch_clearbit, fetch_wikipedia,
    fetch_from_dataset, fetch_from_fortune500_cache,
    fetch_wikimedia_commons, fetch_openverse,
    fetch_duckduckgo, fetch_serpapi_google
)
from cv_processor import (
    fetch_image_as_numpy, extract_colors, compute_phash,
    verify_logo_presence, generate_sift_visualization, generate_canny_visualization
)
from logo_validator import select_best_reference_logos
from fortune500 import is_fortune_500, get_matched_name, get_all_brands, get_brand_category

app = Flask(__name__)
CORS(app, max_age=600)  # cache CORS preflight for 10 min

# ── Brand-level reference cache ───────────────────────────────────────────────
_REF_CACHE     = {}     # brand_norm -> (refs, timestamp)
_REF_CACHE_TTL = 600    # 10 minutes
_REF_CACHE_LOCK = threading.Lock()

# ── Full search-result cache (avoids re-running entire CV pipeline) ────────────
_SEARCH_CACHE     = {}  # brand_norm -> (result_dict, timestamp)
_SEARCH_CACHE_TTL = 300  # 5 minutes
_SEARCH_CACHE_LOCK = threading.Lock()

# Precomputed brands payload for the /brands endpoint
_BRANDS_PAYLOAD = None
_BRANDS_ETAG    = None


@app.errorhandler(Exception)
def handle_exception(e):
    import traceback
    return jsonify({
        "error": f"Internal Server Error: {str(e)}",
        "trace": traceback.format_exc()
    }), 500


@app.route("/health")
def health():
    """Health check endpoint for frontend connectivity test."""
    from fortune500 import DATASET_BRANDS, API_BRANDS
    return jsonify({
        "status": "ok",
        "message": "Brand Recognition API is running",
        "dataset_brands": len(DATASET_BRANDS),
        "api_brands":     len(API_BRANDS),
    })


@app.route("/brands")
def brands():
    """Return full brand list for frontend autocomplete. Cached with ETag."""
    global _BRANDS_PAYLOAD, _BRANDS_ETAG
    if _BRANDS_PAYLOAD is None:
        import json
        data = get_all_brands()
        _BRANDS_PAYLOAD = json.dumps({"brands": data}, separators=(",", ":"))
        _BRANDS_ETAG    = hashlib.md5(_BRANDS_PAYLOAD.encode()).hexdigest()

    if request.headers.get("If-None-Match") == _BRANDS_ETAG:
        return "", 304

    from flask import Response
    return Response(
        _BRANDS_PAYLOAD,
        status=200,
        mimetype="application/json",
        headers={"ETag": _BRANDS_ETAG, "Cache-Control": "public, max-age=3600"},
    )

@app.route("/dataset/<path:filepath>")
def serve_dataset(filepath):
    dataset_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "LogoDet-3K"))
    return send_from_directory(dataset_dir, filepath)


@app.route("/fortune500/<path:filepath>")
def serve_fortune500(filepath):
    """Serve pre-downloaded Fortune 500 logos from datasets/fortune500_logos/"""
    cache_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "datasets", "fortune500_logos"))
    return send_from_directory(cache_dir, filepath)


# ─────────────────────────────────────────────────────────────────────────────
# Helper: build a validated reference logo from multiple sources
# Returns list of (url, bgr, pil, score)  — sorted best-first
# ─────────────────────────────────────────────────────────────────────────────
def _get_validated_refs(brand_clean: str, domain: str = "",
                        dataset_images: list = None,
                        original_brand: str = "",
                        clearbit_result=None,
                        raw_clearbit_result=None) -> list:
    """
    Build and validate reference logo candidates from:
      1. Clearbit (most reliable)
      2. Raw Clearbit (original brand name)
      3. Local dataset images (guaranteed logos)
      4. DuckDuckGo logo search (last resort)

    Wikipedia images are intentionally excluded from references because they
    are often building / product / person photos, not actual logos.

    Returns list of (url, bgr, pil, score) tuples.
    """
    candidate_urls = []

    # 1. Clearbit – use pre-fetched result if available, else fetch
    if clearbit_result:
        candidate_urls.append(clearbit_result["url"])
    else:
        cb = fetch_clearbit(brand_clean, domain)
        if cb:
            candidate_urls.append(cb["url"])

    # 2. Raw Clearbit – use pre-fetched result if available
    if raw_clearbit_result:
        if raw_clearbit_result["url"] not in candidate_urls:
            candidate_urls.append(raw_clearbit_result["url"])
    elif original_brand and original_brand.lower() != brand_clean.lower():
        cb2 = fetch_clearbit(original_brand, "")
        if cb2 and cb2["url"] not in candidate_urls:
            candidate_urls.append(cb2["url"])

    # 3. Dataset images – always logos
    if dataset_images:
        for img in dataset_images[:8]:
            u = img.get("url", "")
            if u and u not in candidate_urls:
                candidate_urls.append(u)

    # Validate & load all candidates
    validated = select_best_reference_logos(candidate_urls, brand=brand_clean)

    # 4. DuckDuckGo fallback – only if nothing validated yet
    if not validated:
        print(f"[refs] No validated refs from Clearbit/dataset for '{brand_clean}' — trying DDG")
        ddg = fetch_duckduckgo(f"{brand_clean} logo transparent white background", limit=5)
        ddg_urls = [i["url"] for i in ddg if i.get("url")]
        if ddg_urls:
            validated = select_best_reference_logos(ddg_urls, brand=brand_clean)

    return validated  # list of (url, bgr, pil, score)


# ─────────────────────────────────────────────────────────────────────────────
# Helper: run CV on one candidate image against all refs; return best result
# ─────────────────────────────────────────────────────────────────────────────
def _cv_check(candidate_url: str, refs: list, brand_clean: str, strict: bool = False):
    """
    Download candidate image and run verify_logo_presence against every ref.
    Returns (is_match, best_conf, best_details, c_bgr) or None if image fails to load.
    """
    c_bgr = fetch_image_as_numpy(candidate_url, timeout=6)
    if c_bgr is None:
        return None

    best_match = False
    best_conf  = 0.0
    best_det   = {}

    for _, r_bgr, r_pil, _ in refs:
        try:
            r_pil_obj = r_pil if r_pil is not None else Image.fromarray(cv2.cvtColor(r_bgr, cv2.COLOR_BGR2RGB))
            is_m, conf, det = verify_logo_presence(
                r_bgr, c_bgr,
                brand_name=brand_clean,
                logo_pil=r_pil_obj,
                strict=strict,
                skip_ocr=True,
                fast=True
            )
            if conf > best_conf:
                best_conf  = conf
                best_match = is_m
                best_det   = det
            if conf > 0.85:  # early exit on very strong match
                break
        except Exception as ex:
            print(f"[_cv_check] ref error: {ex}")
            continue

    return best_match, round(best_conf, 3), best_det, c_bgr


# ─────────────────────────────────────────────────────────────────────────────
# /search
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/search", methods=["GET"])
def search():
    original_brand = request.args.get("brand", "").strip()
    if not original_brand:
        return jsonify({"error": "brand parameter is required"}), 400

    # Snap to canonical name if found
    canonical = get_matched_name(original_brand)
    if canonical:
        original_brand = canonical

    # ── Phase 0: Brand correction ───────────────────────────────────────────
    brand, domain = correct_brand_name(original_brand)
    brand_clean   = brand.lower().replace("'", "").replace(" ", "")
    cache_key     = brand_clean

    # ── Full result cache: skip entire CV pipeline on repeated queries ────────
    with _SEARCH_CACHE_LOCK:
        cached_result = _SEARCH_CACHE.get(cache_key)
    if cached_result:
        result_dict, ts = cached_result
        if time.time() - ts < _SEARCH_CACHE_TTL:
            print(f"[search] Full cache hit for '{brand}'")
            return jsonify(result_dict)

    # ── Phase 1: Parallel fetch – cache + dataset + clearbit + wiki ──────────
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        f_cache    = ex.submit(fetch_from_fortune500_cache, brand, limit=8)
        f_dataset  = ex.submit(fetch_from_dataset, brand, limit=60)
        f_clearbit = ex.submit(fetch_clearbit, brand, domain)
        f_raw_cb   = ex.submit(fetch_clearbit, original_brand, "")
        f_wiki     = ex.submit(fetch_wikipedia, brand)

        try:    cache_images     = f_cache.result(timeout=3)
        except: cache_images     = []
        try:    dataset_images   = f_dataset.result(timeout=12)
        except: dataset_images   = []
        try:    clearbit_img     = f_clearbit.result(timeout=8)
        except: clearbit_img     = None
        try:    raw_cb_img       = f_raw_cb.result(timeout=8)
        except: raw_cb_img       = None
        try:    description, wiki_images = f_wiki.result(timeout=8)
        except: description, wiki_images = "", []

    if cache_images:
        print(f"[search] Found {len(cache_images)} cached logo(s) for '{brand}'")

    # ── Phase 2: Build validated reference logos (with thread-safe cache) ────
    cache_key = brand_clean.lower()
    with _REF_CACHE_LOCK:
        cached_refs = _REF_CACHE.get(cache_key)
    
    if cached_refs and (time.time() - cached_refs[1]) < _REF_CACHE_TTL:
        refs = cached_refs[0]
        print(f"[search] Using cached refs for '{brand}' ({len(refs)} refs)")
    else:
        refs = _get_validated_refs(
            brand_clean=brand_clean,
            domain=domain,
            dataset_images=dataset_images,
            original_brand=original_brand,
            clearbit_result=clearbit_img,
            raw_clearbit_result=raw_cb_img
        )
        if refs:
            _REF_CACHE[cache_key] = (refs, time.time())

    if not refs:
        return jsonify({
            "error": f"Could not find a valid logo reference for '{brand}'. "
                     "Try a more specific brand name."
        }), 404

    primary_ref_url = refs[0][0]
    primary_ref_bgr = refs[0][1]

    # ── Phase 3: DATASET-FIRST strategy ────────────────────────────────────
    # Run CV on local dataset images first (fast — reads from disk).
    # Only call web APIs if dataset yields < 6 verified results.
    seen_urls = set()
    verified  = []
    rejected  = 0
    api_fetched = []   # raw API images — shown separately in frontend

    def _add_url_to_seen(url):
        key = url.split("?")[0].replace("https://", "").replace("http://", "").lower()
        if key in seen_urls:
            return False
        seen_urls.add(key)
        return True

    # Build the fast (local-first) candidate list
    # Priority: Fortune 500 Cache → Clearbit → LogoDet-3K dataset
    dataset_candidates = []
    for img in cache_images:
        u = img.get("url", "")
        if _add_url_to_seen(u):
            dataset_candidates.append(img)
    if clearbit_img:
        u = clearbit_img["url"]
        if _add_url_to_seen(u):
            dataset_candidates.append(clearbit_img)
    if raw_cb_img and raw_cb_img["url"] != (clearbit_img["url"] if clearbit_img else ""):
        u = raw_cb_img["url"]
        if _add_url_to_seen(u):
            dataset_candidates.append(raw_cb_img)
    for img in dataset_images:
        u = img.get("url", "")
        if _add_url_to_seen(u):
            dataset_candidates.append(img)

    def _process(img_dict, strict=False):
        url    = img_dict.get("url", "")
        result = _cv_check(url, refs, brand_clean, strict=strict)
        if result is None:
            return None

        is_match, conf, details, _ = result
        if is_match:
            out = dict(img_dict)
            out["confidence"]    = conf
            out["match_details"] = details
            out["cv_verified"]   = True
            out["sift_score"]    = details.get("sift_score", details.get("sift_raw", 0))
            if url == primary_ref_url:
                out["is_reference"]      = True
                out["is_best_reference"] = True
                out["confidence"]        = max(conf, 1.0)
            return ("verified", out)
        return ("rejected", img_dict)

    # Strict variant for web API images — reduces false positives from product photos
    def _process_api(img_dict):
        return _process(img_dict, strict=True)

    # --- Phase 3a: CV on dataset candidates (fast — local disk) ---
    MAX_DATASET_CV = 20
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futures = {ex.submit(_process, img): img for img in dataset_candidates[:MAX_DATASET_CV]}
        for fut in concurrent.futures.as_completed(futures):
            res = fut.result()
            if res is None:
                rejected += 1
                continue
            rtype, rimg = res
            if rtype == "verified":
                verified.append(rimg)
            else:
                rejected += 1
            if len(verified) >= 12:
                break

    # --- Phase 3b: ALWAYS run web APIs to supplement results ---
    print(f"[search] Running web APIs for '{brand}' (verified so far: {len(verified)})")

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        # Fire all 4 APIs simultaneously
        f_ddg       = ex.submit(fetch_duckduckgo, brand, limit=25)
        f_commons   = ex.submit(fetch_wikimedia_commons, brand, limit=15)
        f_openverse = ex.submit(fetch_openverse, brand, limit=10)
        f_google    = ex.submit(fetch_serpapi_google, brand, limit=10)

        fetch_futures = [f_ddg, f_commons, f_openverse, f_google]
        cv_futures = {}

        # Add any wiki images from Phase 1 immediately
        for img in wiki_images:
            u = img.get("url", "")
            if _add_url_to_seen(u):
                api_fetched.append(img)
                fut = ex.submit(_process, img, False)   # non-strict for API too
                cv_futures[fut] = img

        # Collect API results as they arrive
        try:
            for f in concurrent.futures.as_completed(fetch_futures, timeout=15):
                try:
                    for img in (f.result(timeout=6) or []):
                        u = img.get("url", "")
                        if _add_url_to_seen(u):
                            api_fetched.append(img)   # always collect for display
                            if len(verified) < 20:    # still need more verified
                                fut = ex.submit(_process, img, False)
                                cv_futures[fut] = img
                except concurrent.futures.TimeoutError:
                    print(f"[search] API fetch timed out — skipping that source")
                except Exception:
                    pass
        except concurrent.futures.TimeoutError:
            print(f"[search] Global API timeout — using results so far")

        for f in fetch_futures:
            f.cancel()

        # Collect CV results from API images
        if cv_futures:
            for fut in concurrent.futures.as_completed(cv_futures, timeout=25):
                try:
                    res = fut.result(timeout=8)
                except Exception:
                    rejected += 1
                    continue
                if res is None:
                    rejected += 1
                    continue
                rtype, rimg = res
                if rtype == "verified":
                    verified.append(rimg)
                else:
                    rejected += 1
                if len(verified) >= 20:
                    break

    # If CV found nothing at all, show raw API images with low confidence so user sees something
    if not verified and api_fetched:
        print(f"[search] CV found 0 verified — showing top API images unverified")
        for img in api_fetched[:12]:
            out = dict(img)
            out["confidence"]    = 0.1
            out["cv_verified"]   = False
            out["match_details"] = {}
            verified.append(out)


    # ── Phase 4: Sort results by: is_reference > dataset source > confidence ────────────────
    def sort_key(img):
        is_ref      = img.get("is_best_reference", False)
        is_dataset  = img.get("source") in ("LogoDet-3K Dataset", "Dataset Cache")
        match_score = img.get("match_score", 0)
        confidence  = img.get("confidence", 0)
        return (is_ref, is_dataset, match_score, confidence)

    verified.sort(key=sort_key, reverse=True)

    # ── Phase 5: Pre-generate SIFT visualizations for top 5 results ───────────────
    def _gen_viz(img):
        try:
            c_bgr = fetch_image_as_numpy(img["url"], timeout=6)
            if c_bgr is not None and primary_ref_bgr is not None:
                viz, stats = generate_sift_visualization(primary_ref_bgr, c_bgr, return_stats=True)
                canny_viz  = generate_canny_visualization(primary_ref_bgr, c_bgr)
                if viz:
                    img["visualization"] = viz
                    img["sift_stats"]    = stats
                if canny_viz:
                    img["canny_visualization"] = canny_viz
        except Exception:
            pass

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        list(ex.map(_gen_viz, verified))

    # ── Phase 6: Accuracy breakdown ────────────────────────────────────────────
    total    = len(verified)
    accurate = sum(1 for i in verified if i.get("cv_verified"))
    accuracy = round(accurate / total * 100, 1) if total > 0 else 0.0

    dataset_verified = [i for i in verified if i.get("source") in ("LogoDet-3K Dataset", "Dataset Cache")]
    api_verified     = [i for i in verified if i.get("source") not in ("LogoDet-3K Dataset", "Dataset Cache")]
    dataset_accuracy = round(len(dataset_verified) / total * 100, 1) if total > 0 else 0.0
    api_accuracy     = round(len(api_verified)     / total * 100, 1) if total > 0 else 0.0
    avg_confidence   = round(sum(i.get("confidence", 0) for i in verified) / total, 3) if total > 0 else 0.0

    cv_signal_counts: dict = {}
    for img in verified:
        det = img.get("match_details", {})
        for key in ("is_sift_match", "is_template_match", "is_orb_match",
                    "is_shape_match", "is_phash_match", "text_detected"):
            if det.get(key):
                label = key.replace("is_", "").replace("_match", "").upper()
                cv_signal_counts[label] = cv_signal_counts.get(label, 0) + 1

    # ── Phase 7: Extract brand colors from reference ────────────────────────
    colors = extract_colors(primary_ref_bgr, k=5) if primary_ref_bgr is not None else []
    phash  = compute_phash(primary_ref_url) if primary_ref_url else None

    # Brand category from registry
    brand_category = get_brand_category(brand)

    # Log ground truth
    try:
        import json, datetime
        with open("ground_truth_history.jsonl", "a") as f:
            f.write(json.dumps({
                "timestamp":      datetime.datetime.now().isoformat(),
                "brand":          brand,
                "category":       brand_category,
                "best_reference": primary_ref_url,
                "refs_count":     len(refs),
                "verified_count": len(verified),
                "accuracy":       accuracy,
                "avg_confidence": avg_confidence,
            }) + "\n")
    except Exception:
        pass

    return jsonify({
        "brand":              brand,
        "original_query":     original_brand,
        "brand_category":     brand_category,
        "description":        description,
        "images":             verified,
        "api_raw_images":     api_fetched[:30],  # raw unverified API images for display
        "colors":             colors,
        "similarity_hash":    phash,
        # ── Accuracy metrics ──────────────────────────────────────────────────
        "accuracy_score":     accuracy,         # overall % of cv_verified images
        "dataset_accuracy":   dataset_accuracy, # % of results from LogoDet-3K
        "api_accuracy":       api_accuracy,     # % of results from web APIs
        "avg_confidence":     avg_confidence,   # mean confidence 0-1
        "cv_signals":         cv_signal_counts, # {"SIFT": 3, "TEMPLATE": 2, ...}
        "reference_logo_url": primary_ref_url,
        "verified_count":     len(verified),
        "rejected_count":     rejected,
        "dataset_count":      len(dataset_verified),
        "api_count":          len(api_verified),
    })


# ─────────────────────────────────────────────────────────────────────────────
# /verify_upload
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/verify_upload", methods=["POST"])
def verify_upload():
    brand = request.form.get("brand", "").strip()
    files = request.files.getlist("images")
    reference_file = request.files.get("reference_image")

    if not files:
        # Fallback to check for single image if "images" list is empty
        single_file = request.files.get("image")
        if single_file:
            files = [single_file]

    if not brand or not files:
        return jsonify({"error": "Brand and at least one image are required"}), 400

    brand_clean, domain = correct_brand_name(brand)
    brand_norm = brand_clean.lower().replace("'", "").replace(" ", "")

    # ── Handle Custom Reference Image ─────────────────────────────────────
    refs = []
    if reference_file:
        ref_bytes = reference_file.read()
        ref_nparr = np.frombuffer(ref_bytes, np.uint8)
        ref_bgr = cv2.imdecode(ref_nparr, cv2.IMREAD_COLOR)
        if ref_bgr is not None:
            refs = [("", ref_bgr, None, 1.0)]
        else:
            return jsonify({"error": "Invalid custom reference image"}), 400
    else:
        # ── Get validated reference logos dynamically (up to 10 dataset images) ──
        dataset_images = fetch_from_dataset(brand_norm, limit=10)
        refs = _get_validated_refs(
            brand_clean=brand_norm,
            domain=domain,
            dataset_images=dataset_images,
            original_brand=brand
        )

    if not refs:
        return jsonify({
            "error": f"Could not find a valid logo reference for '{brand}'. "
                     "Try a different brand name or upload a custom reference."
        }), 400

    results = []

    for file in files:
        # ── Load uploaded image ───────────────────────────────────────────────
        file_bytes   = file.read()
        nparr        = np.frombuffer(file_bytes, np.uint8)
        uploaded_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if uploaded_bgr is None:
            results.append({
                "filename": file.filename,
                "error": "Invalid image file — could not decode"
            })
            continue

        # ── Multi-ref verification ────────────────────────────────────────────
        best_match   = False
        best_conf    = 0.0
        best_details = {}
        best_ref_bgr = refs[0][1]

        for _, r_bgr, r_pil, _ in refs:
            r_pil_obj = r_pil if r_pil else Image.fromarray(cv2.cvtColor(r_bgr, cv2.COLOR_BGR2RGB))
            is_m, conf, det = verify_logo_presence(
                r_bgr, uploaded_bgr,
                brand_name=brand_norm,
                logo_pil=r_pil_obj,
                strict=True
            )
            if conf > best_conf:
                best_conf    = conf
                best_match   = is_m
                best_details = det
                best_ref_bgr = r_bgr

            # Early exit on strong match
            is_strong = det.get("sift_score", 0) >= 12 or det.get("template_score", 0) > 0.6
            if is_m and (conf > 0.85 or is_strong):
                break

        # ── Generate visualizations ───────────────────────────────────────────
        visualization,   sift_stats = generate_sift_visualization(best_ref_bgr, uploaded_bgr, return_stats=True)
        canny_visualization         = generate_canny_visualization(best_ref_bgr, uploaded_bgr)

        results.append({
            "filename":             file.filename,
            "is_match":             best_match,
            "confidence":           round(best_conf, 3),
            "match_details":        best_details,
            "visualization":        visualization,
            "canny_visualization":  canny_visualization,
            "sift_stats":           sift_stats,
            "reference_logo_url":   refs[0][0],
        })

    return jsonify({"results": results})


# ─────────────────────────────────────────────────────────────────────────────
# /visualize_match  — on-demand SIFT visualization for any search result image
# ─────────────────────────────────────────────────────────────────────────────
@app.route("/visualize_match", methods=["POST"])
def visualize_match():
    brand     = request.form.get("brand", "").strip()
    image_url = request.form.get("image_url")
    file      = request.files.get("image")

    if not brand or (not image_url and not file):
        return jsonify({"error": "Brand and either image_url or file are required"}), 400

    brand_clean, domain = correct_brand_name(brand)
    brand_norm = brand_clean.lower().replace("'", "").replace(" ", "")

    # ── Get validated reference ───────────────────────────────────────────
    dataset_images = fetch_from_dataset(brand_norm, limit=3)
    refs = _get_validated_refs(
        brand_clean=brand_norm,
        domain=domain,
        dataset_images=dataset_images,
        original_brand=brand
    )

    if not refs:
        return jsonify({"error": f"No validated logo reference found for '{brand}'"}), 400

    ref_bgr = refs[0][1]

    # ── Load candidate ────────────────────────────────────────────────────
    if file:
        file_bytes = file.read()
        nparr      = np.frombuffer(file_bytes, np.uint8)
        cand_bgr   = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    else:
        cand_bgr = fetch_image_as_numpy(image_url)

    if cand_bgr is None:
        return jsonify({"error": "Could not load candidate image"}), 400

    # ── Run full CV to get metrics ────────────────────────────────────────
    r_pil = refs[0][2] if refs[0][2] else Image.fromarray(cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2RGB))
    is_m, conf, details = verify_logo_presence(
        ref_bgr, cand_bgr,
        brand_name=brand_norm,
        logo_pil=r_pil,
        strict=False
    )

    visualization, sift_stats = generate_sift_visualization(ref_bgr, cand_bgr, return_stats=True)
    canny_viz                 = generate_canny_visualization(ref_bgr, cand_bgr)

    if not visualization:
        return jsonify({"error": "Failed to generate SIFT visualization"}), 400

    return jsonify({
        "visualization":        visualization,
        "canny_visualization":  canny_viz,
        "sift_stats":           sift_stats,
        "is_match":             is_m,
        "confidence":           round(conf, 3),
        "match_details":        details,
        "reference_logo_url":   refs[0][0],
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)
