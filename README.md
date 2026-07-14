# Brand Image Retrieval System

A full-stack brand logo search application built with **React + Vite** (frontend) and **Python Flask** (backend).  
No paid APIs, no API keys — 100% free and open-source.

---

## 👔 Executive Summary (For CEO)

The system works like a **brand image search engine**. 

When a user enters a brand name like *McDonald’s*, the backend does not just do a simple lookup. It collects images from multiple free, open-source image platforms simultaneously (Openverse, Wikimedia Commons, Unsplash, Wikipedia). 

Instead of directly showing raw web results, the system handles real-world edge cases:
- **Automatic Typo Correction**: If a user types "mcdonals", the system auto-corrects it to "McDonald's" using Wikipedia's search engine APIs.
- **Image Processing & AI**: It uses OpenCV to extract the dominant color palettes from the brand's logo, and perceptual image hashing (`imagehash`) to identify image structures.
- **Data Aggregation**: The final output is not random web images. It is a highly relevant, aggregated list of brand images, storefronts, and official logos.

This ensures a robust, accurate workflow using a modern **React.js / Tailwind CSS** frontend and a powerful **Python API** backend.

---

## ✨ Features

| Feature | Detail |
|---|---|
| Auto-Typo Correction | Wikipedia OpenSearch API |
| 3,000+ offline brand SVGs | `simple-icons` npm package |
| Brand description | Wikipedia REST API |
| Storefronts & Brand Images | Openverse API & Wikimedia Commons API |
| Dominant colour extraction | OpenCV K-Means clustering |
| Perceptual image hash | `imagehash` library |
| Click-to-copy colour swatches | Frontend |
| Dark, animated UI | Tailwind CSS + custom CSS |

---

## 📁 Project Structure

```
intern_project/
├── backend/
│   ├── app.py            ← Python API server (port 5000)
│   ├── cv_processor.py   ← OpenCV colour extraction + imagehash
│   ├── logo_fetcher.py   ← Aggregates Openverse, Wiki, Clearbit
│   └── requirements.txt
└── frontend/
    ├── index.html
    ├── vite.config.js
    ├── tailwind.config.js
    ├── postcss.config.js
    ├── package.json
    └── src/
        ├── main.jsx
        ├── App.jsx
        ├── index.css
        └── components/
            ├── SearchBar.jsx
            ├── LogoCard.jsx
            ├── ImageGrid.jsx
            └── ColorSwatches.jsx
```

---

## 🛠 Setup & Run

### Prerequisites

- **Python 3.9+** — https://www.python.org/downloads/
- **Bun** (Fast Node.js alternative) — https://bun.sh/

### 1 — Backend

Open a terminal:
```powershell
cd backend

# Install dependencies
pip install -r requirements.txt

# Start the Python API server
python app.py
```
The backend will be available at **http://localhost:5000**.

### 2 — Frontend

Open a **second terminal**:
```powershell
cd frontend

# Install frontend packages using Bun
bun install

# Start the dev server
bun run dev
```
The frontend will be available at **http://localhost:5173**.

---

## 🗂 Data Sources

| Source | URL | Key required? |
|---|---|---|
| Simple Icons | npm package | ❌ No |
| Wikipedia OpenSearch | https://en.wikipedia.org/w/api.php | ❌ No |
| Openverse API | https://api.openverse.engineering | ❌ No |
| Wikimedia Commons | https://en.wikipedia.org/w/api.php | ❌ No |
| Clearbit Logo API | https://logo.clearbit.com/ | ❌ No |

---

## 🧰 Tech Stack

### Frontend
- React 18 + Vite 5
- Tailwind CSS 3
- Axios
- simple-icons

### Backend
- Python Flask + flask-cors
- opencv-python (K-Means colour clustering)
- Pillow (image processing)
- numpy
- scikit-learn
- imagehash (perceptual hashing)
- requests
