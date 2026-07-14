# Models Used, Architecture & Project Flow

A full technical breakdown of the **Brand Logo Detection Engine** — covering every model and algorithm used, why each was chosen, and how data flows end-to-end through the system.

---

## Overview: What This System Does

Given a brand name (e.g., "Nike", "Xiaomi"), the system:
1. Finds a clean **reference logo** from trusted sources.
2. Retrieves a pool of **candidate images** from a dataset or the web.
3. Runs every candidate through a **7-algorithm CV ensemble + 1 AI model** to verify it actually contains the brand logo.
4. Returns only the verified results with per-algorithm confidence scores.

---

## Models & Algorithms Used

The system uses a **hybrid approach** — deterministic computer vision algorithms combined with one deep learning model — each serving a distinct purpose.

---

### 1. SIFT + RANSAC (Scale-Invariant Feature Transform)
**Weight in final confidence score: 15%**

| What it does | Detects distinctive keypoints in both the reference logo and candidate image, computes 128-dimensional descriptors for each, and matches them. RANSAC then filters out geometrically inconsistent matches (outliers) to count only true "inlier" matches. |
|---|---|
| **Why we used it** | SIFT is invariant to scale, rotation, and translation — meaning it can detect the Nike swoosh whether it appears small, large, tilted, or cropped. It is the gold standard for logo-to-photo matching (real-world images of a logo on a product or building). |
| **Key threshold** | ≥ 10 RANSAC inliers = match confirmed |
| **Library** | `cv2.SIFT_create()`, `cv2.drawMatches()` |

---

### 2. ORB (Oriented FAST and Rotated BRIEF)
**Weight in final confidence score: 10%**

| What it does | Detects binary feature descriptors and matches them via Hamming distance. Applies Lowe's ratio test to filter ambiguous matches. |
|---|---|
| **Why we used it** | ORB is patent-free and extremely fast — it serves as a secondary confirmation signal when SIFT is inconclusive. It works especially well on logos with sharp geometric features (triangles, letters, icons). |
| **Key threshold** | ≥ 12 good matches = match confirmed |
| **Library** | `cv2.ORB_create()`, `cv2.BFMatcher(cv2.NORM_HAMMING)` |

---

### 3. Template Matching (Normalized Cross-Correlation)
**Weight in final confidence score: 20%** *(highest weight)*

| What it does | Slides a scaled version of the reference logo across the candidate image at 6 different scale factors. Calculates the pixel-level correlation (TM_CCOEFF_NORMED) at every position. |
|---|---|
| **Why we used it** | The highest-weighted algorithm because it is extremely precise for clean logos on white/transparent backgrounds — the most common case in our dataset. It is run on both raw pixel data and Canny edge maps for dual confirmation. Gaussian blur is applied before edge-based template matching to suppress noise. |
| **Key threshold** | Score ≥ 0.55 = match confirmed; Score ≥ 0.78 (strict mode) = strong match |
| **Library** | `cv2.matchTemplate()`, `cv2.TM_CCOEFF_NORMED` |

---

### 4. pHash (Perceptual Hashing via DCT)
**Weight in final confidence score: 12%**

| What it does | Reduces each image to a 64-bit hash using Discrete Cosine Transform (DCT) on low-frequency components. Compares the Hamming distance between the reference and candidate hashes. |
|---|---|
| **Why we used it** | Extremely fast (microseconds) and robust against JPEG compression artifacts, minor resizing, and slight color shifts. Acts as a quick "fingerprint" check. It catches exact or near-exact logo copies without running any heavy CV. |
| **Key threshold** | Hamming distance ≤ 22 = match confirmed |
| **Library** | `imagehash` (Python), `PIL.Image` |

---

### 5. Canny Edge Detection + Hu Moments (Shape Matching)
**Weight in final confidence score: 10%**

| What it does | Applies Gaussian blur → Canny edge detection → `findContours` → `matchShapes` using Hu Moment invariants to compare the geometric structure of the logo's largest contour against the candidate. |
|---|---|
| **Why we used it** | Shape is a brand's most fundamental visual identity — the Nike swoosh curve, the Apple silhouette, the Target bullseye rings. Hu Moments are invariant to scale, rotation, and translation, making them ideal for matching logo outlines regardless of size. Gaussian blur was added to suppress JPEG noise before edge detection. |
| **Key threshold** | Normalized shape score ≥ 0.65 = match |
| **Library** | `cv2.Canny()`, `cv2.findContours()`, `cv2.matchShapes()` |

---

### 6. Color Histogram Similarity
**Weight in final confidence score: 10%**

| What it does | Extracts the dominant K=5 color clusters using K-Means clustering on both images. Compares normalized RGB histograms using Bhattacharyya distance. |
|---|---|
| **Why we used it** | Brand colors are one of the strongest identity signals. Coca-Cola red, McDonald's yellow, Starbucks green — color provides a fast, cheap rejection signal. An image that doesn't share dominant colors with the reference logo is almost certainly not the same logo. |
| **Key threshold** | Color similarity score ≥ 0.45 = passes color gate |
| **Library** | `cv2.calcHist()`, `cv2.compareHist()`, `cv2.HISTCMP_BHATTACHARYYA` |

---

### 7. OCR — EasyOCR / Tesseract (Text Detection)
**Weight in final confidence score: 8%**

| What it does | Runs optical character recognition on the candidate image and checks if the brand name appears in the detected text. |
|---|---|
| **Why we used it** | Many logos are wordmarks (e.g., "SAMSUNG", "DELL", "IBM") — pure text with a specific typeface. For these brands, OCR is the single most reliable signal. EasyOCR is preferred (deep learning-based, more accurate); Pytesseract is the fallback. OCR is skipped in fast/search mode to save time. |
| **Primary engine** | `easyocr.Reader(['en'])` |
| **Fallback** | `pytesseract` |

---

### 8. CLIP — OpenAI's Vision-Language Model *(Deep Learning)*
**Weight in final confidence score: 15%**

| What it does | Uses **CLIP (Contrastive Language-Image Pretraining)** — a zero-shot image classifier trained by OpenAI on 400 million image-text pairs. Given an image, it scores it against natural language labels like `"logo of Nike"`, `"photo of Nike"`, `"not a logo"`, and `"random image"`. |
|---|---|
| **Why we used it** | CLIP adds semantic understanding that pure CV cannot provide. It understands *context* — it can distinguish a Nike product shot from an actual Nike logo graphic, even when SIFT/ORB fail because the feature patterns differ. It is especially useful for brands not in the dataset. |
| **Model used** | `openai/clip-vit-base-patch32` (Vision Transformer, 32×32 patches) |
| **Runs on** | CPU (no GPU required) |
| **Library** | HuggingFace `transformers`, `pipeline("zero-shot-image-classification")` |
| **When it fires** | CLIP score ≥ 0.85 alone is sufficient to declare a match, regardless of other signals |

---

## Final Confidence Score Formula

All 8 signals are combined into a single weighted confidence score:

```
confidence = (pHash × 0.12) + (SIFT × 0.15) + (Template × 0.20)
           + (ORB × 0.10)  + (Color × 0.10) + (Shape × 0.10)
           + (OCR × 0.08)  + (CLIP × 0.15)
```

A match is declared if **any** of the following are true:
- pHash Hamming distance ≤ 22
- OCR detects the brand name in the image
- CLIP score ≥ 0.85
- Combined confidence ≥ threshold **AND** at least one strong CV signal passes

---

## End-to-End System Flow

```
User types brand name
        │
        ▼
┌──────────────────────────────────────────────────────┐
│  PHASE 0: Brand Name Correction                       │
│  • Clearbit Autocomplete API → canonical name + domain│
│  • Wikipedia Search → full company name               │
└──────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────┐
│  PHASE 1: Parallel Data Fetch (5 threads)             │
│  • Fortune 500 local logo cache                       │
│  • LogoDet-3K local dataset (up to 60 images)         │
│  • Clearbit Logo API (reference anchor)               │
│  • Wikipedia thumbnail                                │
└──────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────┐
│  PHASE 2: Reference Logo Validation                   │
│  • Tests each candidate reference for logo quality    │
│    (transparency ratio, edge density, aspect ratio)   │
│  • Returns a ranked list of up to 10 clean references │
│  • Falls back to DuckDuckGo for unknown brands        │
└──────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────┐
│  PHASE 3a: Dataset CV Verification (12 threads)       │
│  • Runs all 8 algorithms on dataset images            │
│  • strict=False (trusted source)                      │
│  • Early exit after 12 verified matches               │
└──────────────────────────────────────────────────────┘
        │ (only if brand not in dataset)
        ▼
┌──────────────────────────────────────────────────────┐
│  PHASE 3b: Web API Fallback (16 threads, pipelined)   │
│  • DuckDuckGo + SerpApi + Wikimedia + Openverse       │
│  • All 4 APIs fire simultaneously                     │
│  • CV runs immediately as each API returns results    │
│  • strict=True (untrusted web source)                 │
│  • TimeoutError handled gracefully (no crash)         │
└──────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────┐
│  PHASE 4: Sort & Rank                                 │
│  • Reference logo first → Dataset images → API images │
│  • Sorted by: confidence score descending             │
└──────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────┐
│  PHASE 5: Visualization Generation (10 threads)       │
│  • SIFT keypoint match image (cv2.drawMatches)        │
│  • Canny edge side-by-side comparison                 │
│  • Both encoded as base64 JPEG for the frontend       │
└──────────────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────────────┐
│  PHASE 6: Results sent to React Frontend              │
│  • Per-image: confidence, all 8 algorithm scores      │
│  • SIFT keypoint visualization                        │
│  • Canny edge visualization                           │
│  • Overall accuracy breakdown                         │
└──────────────────────────────────────────────────────┘
        │
        ▼
     User sees verified logo grid with full CV breakdown
```

---

## Why a Hybrid Approach (CV + Deep Learning)?

| Pure Deep Learning | Pure Classical CV | Our Hybrid |
|---|---|---|
| Needs GPU | No GPU | No GPU needed |
| Black box — unexplainable | Fully explainable | Explainable (visualizations) |
| Hallucinates confident wrong answers | Strict geometric matching | Best of both worlds |
| Needs large labeled dataset to train | No training needed | No training needed |
| Slow on CPU | Very fast | Fast, with semantic safety net |

CLIP is used **only as a supporting signal** (15% weight), not as the sole decision-maker. This prevents deep learning hallucinations from overriding solid geometric evidence from SIFT or Template Matching.
