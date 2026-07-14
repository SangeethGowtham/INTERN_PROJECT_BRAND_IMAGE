import re
import requests
import os
import concurrent.futures


_HEADERS = {"User-Agent": "LogoSearchBot/1.0 (educational project)"}
_WIKI_OPENSEARCH = "https://en.wikipedia.org/w/api.php?action=opensearch&search={}&limit=1&namespace=0&format=json"
_WIKI_COMMONS_API = "https://en.wikipedia.org/w/api.php"
_WIKI_REST = "https://en.wikipedia.org/api/rest_v1/page/summary/{}"
_OPENVERSE_API = "https://api.openverse.engineering/v1/images/"


def correct_brand_name(brand: str) -> tuple[str, str]:
    domain = ""
    corrected_name = brand

    def get_clearbit():
        try:
            url = f"https://autocomplete.clearbit.com/v1/companies/suggest?query={requests.utils.quote(brand)}"
            r = requests.get(url, timeout=3, headers=_HEADERS)
            if r.status_code == 200:
                data = r.json()
                if data and len(data) > 0:
                    return data[0].get("name", brand), data[0].get("domain", "")
        except Exception: pass
        return brand, ""

    def get_wiki_correction(name):
        try:
            search_query = f"{name} company"
            search_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={requests.utils.quote(search_query)}&utf8=&format=json"
            r = requests.get(search_url, timeout=3, headers=_HEADERS)
            if r.status_code == 200:
                data = r.json()
                results = data.get("query", {}).get("search", [])
                if results:
                    title = results[0]["title"]
                    first_word = name.split()[0].lower()
                    if first_word in title.lower():
                        return title
        except Exception: pass
        return name

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        f_clearbit = executor.submit(get_clearbit)
        f_wiki = executor.submit(get_wiki_correction, brand) # Use original brand for wiki as well
        
        try:
            c_name, c_domain = f_clearbit.result(timeout=2)
            domain = c_domain
        except Exception:
            c_name = brand

        try:
            w_name = f_wiki.result(timeout=2)
            # Only use wiki name if it's more descriptive or different
            if w_name and len(w_name) > len(c_name):
                corrected_name = w_name
            else:
                corrected_name = c_name
        except Exception:
            corrected_name = c_name

    return corrected_name, domain


def fetch_clearbit(brand: str, domain: str = ""):
    if domain:
        url = f"https://logo.clearbit.com/{domain}"
    else:
        clean = re.sub(r"[^a-z0-9]", "", brand.lower())
        url = f"https://logo.clearbit.com/{clean}.com"
    try:
        r = requests.head(url, timeout=6, headers=_HEADERS)
        if r.status_code == 200:
            return {"url": url, "source": "Clearbit", "type": "logo"}
    except Exception:
        pass
    return None


def fetch_wikipedia(brand: str) -> tuple[str, list[dict]]:
    url = _WIKI_REST.format(requests.utils.quote(brand))
    try:
        r = requests.get(url, timeout=10, headers=_HEADERS)
        if r.status_code == 200:
            data = r.json()
            description = data.get("extract", "")
            images = []
            thumb = data.get("thumbnail", {}).get("source")
            if thumb:
                images.append({"url": thumb, "source": "Wikipedia", "type": "thumbnail"})
            orig = data.get("originalimage", {}).get("source")
            if orig and orig != thumb:
                images.append({"url": orig, "source": "Wikipedia", "type": "original"})
            return description, images
    except Exception:
        pass
    return "", []


def fetch_wikimedia_commons(brand: str, limit: int = 20) -> list[dict]:
    """Search Wikimedia Commons with multiple query variations for better coverage."""
    all_images = []
    seen_urls = set()
    
    # Multiple search queries to cast a wider net — logo-focused only
    queries = [
        f"{brand} logo",
        f"{brand} brand logo SVG",
        f"{brand} logo icon vector trademark",
    ]
    
    for query in queries:
        if len(all_images) >= limit:
            break
        search_params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srnamespace": "6",
            "srlimit": min(limit, 15),
            "format": "json",
        }
        try:
            r = requests.get(_WIKI_COMMONS_API, params=search_params, timeout=10, headers=_HEADERS)
            r.raise_for_status()
            results = r.json().get("query", {}).get("search", [])
            titles = [item["title"] for item in results]
            if not titles:
                continue

            info_params = {
                "action": "query",
                "titles": "|".join(titles[:limit]),
                "prop": "imageinfo",
                "iiprop": "url|mime|extmetadata",
                "format": "json",
            }
            r2 = requests.get(_WIKI_COMMONS_API, params=info_params, timeout=10, headers=_HEADERS)
            r2.raise_for_status()
            pages = r2.json().get("query", {}).get("pages", {})
            for page in pages.values():
                info_list = page.get("imageinfo", [])
                if not info_list:
                    continue
                info = info_list[0]
                mime = info.get("mime", "")
                if not mime.startswith("image/"):
                    continue
                image_url = info.get("url", "")
                if not image_url or image_url in seen_urls:
                    continue
                seen_urls.add(image_url)
                ext = info.get("extmetadata", {})
                caption = (
                    ext.get("ImageDescription", {}).get("value", "")
                    or ext.get("ObjectName", {}).get("value", "")
                )
                caption = re.sub(r"<[^>]+>", "", caption).strip()
                all_images.append({
                    "url": image_url,
                    "source": "Wikimedia Commons",
                    "type": "brand_image",
                    "caption": caption,
                })
        except Exception:
            pass
    return all_images


def fetch_openverse(brand: str, limit: int = 15) -> list[dict]:
    """Search Openverse with multiple queries for wider coverage."""
    all_images = []
    seen_urls = set()
    
    queries = [
        f"{brand} logo",
        f"{brand} official brand logo",
        f"{brand} logo transparent PNG",
    ]
    
    per_query = max(5, limit // len(queries))
    
    for query in queries:
        if len(all_images) >= limit:
            break
        try:
            params = {"q": query, "page_size": per_query}
            r = requests.get(_OPENVERSE_API, params=params, timeout=10, headers=_HEADERS)
            if r.status_code == 200:
                results = r.json().get("results", [])
                for item in results:
                    url = item.get("url")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        all_images.append({
                            "url": url,
                            "source": "Openverse",
                            "type": "brand_image",
                            "caption": item.get("title", "")
                        })
        except Exception:
            pass
    return all_images


def fetch_duckduckgo(brand: str, limit: int = 25) -> list[dict]:
    """Fetches images from DuckDuckGo — great for real-world photos of logos on buildings, signs etc."""
    all_images = []
    seen_urls = set()
    
    queries = [
        f"{brand} logo transparent",
        f"{brand} official logo PNG",
        f"{brand} logo icon brand mark",
        f"{brand} SVG logo vector",
    ]
    
    per_query = max(5, limit // len(queries))
    
    try:
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS
        
        with DDGS() as ddgs:
            for query in queries:
                if len(all_images) >= limit:
                    break
                try:
                    results = ddgs.images(query, max_results=per_query)
                    for res in results:
                        url = res.get("image")
                        if url and url not in seen_urls:
                            seen_urls.add(url)
                            all_images.append({
                                "url": url,
                                "source": "DuckDuckGo",
                                "type": "brand_image",
                                "caption": res.get("title", "")
                            })
                except Exception:
                    pass
    except ImportError:
        print("duckduckgo-search not installed. Skipping DDG fetch.")
    except Exception as e:
        print(f"DuckDuckGo fetch error: {e}")
    return all_images


# ── Known LogoDet-3K categories ──────────────────────────────────────────────
_DATASET_CATEGORIES = ["Food", "Leisure", "Medical", "Necessities", "Others", "Sports", "Transportation"]


def fetch_from_dataset(brand: str, limit: int = 50) -> list[dict]:
    """
    Fetch images from the local LogoDet-3K dataset.
    Only returns results for EXACT or very close name matches to prevent
    false positives like 'chandelle' matching 'chanel'.
    Picks only the single best-matching folder.
    """
    images = []
    dataset_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "LogoDet-3K"))
    if not os.path.exists(dataset_dir):
        return images

    brand_clean = re.sub(r"[^a-z0-9]", "", brand.lower().strip())
    if not brand_clean:
        return images

    best_score       = 0
    best_folder_path = None
    best_folder_name = None
    best_category    = None

    try:
        for category in _DATASET_CATEGORIES:
            cat_path = os.path.join(dataset_dir, category)
            if not os.path.isdir(cat_path):
                continue
            with os.scandir(cat_path) as folders:
                for folder_entry in folders:
                    if not folder_entry.is_dir():
                        continue
                    fn_clean    = re.sub(r"[^a-z0-9]", "", folder_entry.name.lower())
                    fn_nosuffix = re.sub(r"-?\d+$", "", fn_clean)

                    score = 0
                    if brand_clean == fn_clean or brand_clean == fn_nosuffix:
                        score = 4   # perfect match
                    elif fn_nosuffix and brand_clean == fn_nosuffix:
                        score = 3
                    elif fn_clean.startswith(brand_clean) and len(brand_clean) >= 4:
                        score = 2   # e.g. "sony" starts "sony2"

                    if score > best_score:
                        best_score       = score
                        best_folder_path = folder_entry.path
                        best_folder_name = folder_entry.name
                        best_category    = category
    except Exception as e:
        print(f"[fetch_from_dataset] Scan error: {e}")

    if best_score < 2 or best_folder_path is None:
        print(f"[fetch_from_dataset] No confident match for '{brand}' (best_score={best_score})")
        return images

    print(f"[fetch_from_dataset] Matched '{brand}' -> '{best_folder_name}' (score={best_score})")
    try:
        with os.scandir(best_folder_path) as img_entries:
            for img_entry in sorted(img_entries, key=lambda e: e.name):
                if img_entry.is_file() and img_entry.name.lower().endswith(('.jpg', '.jpeg', '.png')):
                    img_url = f"http://127.0.0.1:5000/dataset/{best_category}/{best_folder_name}/{img_entry.name}"
                    images.append({
                        "url":         img_url,
                        "source":      "LogoDet-3K Dataset",
                        "type":        "brand_image",
                        "caption":     f"{best_folder_name} — {best_category}",
                        "category":    best_category,
                        "match_score": best_score,
                    })
                    if len(images) >= limit:
                        break
    except Exception as e:
        print(f"[fetch_from_dataset] Image scan error: {e}")

    return images




def fetch_serpapi_google(brand: str, limit: int = 20) -> list[dict]:
    """
    Fetch images from Google via the free SerpApi proxy at serpapi.com.
    Falls back gracefully if not available.
    """
    images = []
    # This uses the free tier of serpapi which doesn't require an API key for basic use
    try:
        params = {
            "q": f"{brand} logo OR {brand} building sign",
            "tbm": "isch",
            "ijn": "0",
            "engine": "google_images",
        }
        url = "https://serpapi.com/search.json"
        r = requests.get(url, params=params, timeout=10, headers=_HEADERS)
        if r.status_code == 200:
            results = r.json().get("images_results", [])
            for item in results[:limit]:
                img_url = item.get("original") or item.get("thumbnail")
                if img_url:
                    images.append({
                        "url": img_url,
                        "source": "Google Images",
                        "type": "brand_image",
                        "caption": item.get("title", "")
                    })
    except Exception:
        pass
    return images


def fetch_from_fortune500_cache(brand: str, limit: int = 5) -> list[dict]:
    """
    Fetch logo from the pre-downloaded brand logo cache (datasets/fortune500_logos/).
    Fastest source — local PNG files, no network needed.
    Returns matching images as dicts compatible with the rest of the pipeline.
    """
    images = []
    cache_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "datasets", "fortune500_logos"))
    if not os.path.exists(cache_dir):
        return images

    brand_clean = re.sub(r"[^a-z0-9]", "", brand.lower())
    first_word = brand.split()[0].lower() if brand.split() else brand_clean
    first_word_clean = re.sub(r"[^a-z0-9]", "", first_word)

    try:
        with os.scandir(cache_dir) as entries:
            for entry in entries:
                if not entry.is_file():
                    continue
                name_lower = entry.name.lower()
                if not name_lower.endswith(('.png', '.jpg', '.jpeg')):
                    continue
                if name_lower.startswith('_'):
                    continue

                stem = re.sub(r"[^a-z0-9]", "", os.path.splitext(entry.name)[0].lower())

                match = False
                if brand_clean == stem or first_word_clean == stem:
                    match = True
                elif brand_clean in stem and len(brand_clean) >= 3:
                    match = True
                elif stem in brand_clean and len(stem) >= 3:
                    match = True
                elif first_word_clean and first_word_clean in stem and len(first_word_clean) >= 3:
                    match = True

                if match:
                    display_name = os.path.splitext(entry.name)[0]
                    img_url = f"http://127.0.0.1:5000/fortune500/{entry.name}"
                    images.append({
                        "url":         img_url,
                        "source":      "Dataset Cache",
                        "source_type": "local_cache",
                        "type":        "logo",
                        "caption":     f"{display_name} logo",
                    })
                    if len(images) >= limit:
                        return images
    except Exception as e:
        print(f"[fetch_from_fortune500_cache] Error: {e}")

    return images
