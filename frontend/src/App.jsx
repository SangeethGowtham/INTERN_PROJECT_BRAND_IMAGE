import { useState, useCallback, useEffect } from 'react'
import axios from 'axios'
import * as simpleIcons from 'simple-icons'
import SearchBar from './components/SearchBar'
import ImageGrid from './components/ImageGrid'
import ColorSwatches from './components/ColorSwatches'
import ImageUploadTester from './components/ImageUploadTester'

// ─── Simple Icons helper ──────────────────────────────────────────────────────
function getSimpleIcon(brandName) {
  if (!brandName) return null
  const normalized = brandName.toLowerCase().replace(/[^a-z0-9]/g, '')
  const key = `si${normalized.charAt(0).toUpperCase()}${normalized.slice(1)}`
  return simpleIcons[key] || null
}

// ─── Skeleton loader ──────────────────────────────────────────────────────────
function SkeletonCard() {
  return (
    <div className="premium-card overflow-hidden">
      <div className="shimmer-loader h-40 w-full" />
      <div className="p-4 space-y-3 border-t border-zinc-800/50">
        <div className="shimmer-loader h-3 w-2/3 rounded-full" />
        <div className="shimmer-loader h-3 w-1/3 rounded-full opacity-50" />
      </div>
    </div>
  )
}

function LoadingSkeleton() {
  return (
    <div className="space-y-8 animate-fade-in">
      <div className="premium-card p-8 space-y-4">
        <div className="shimmer-loader h-8 w-1/3 rounded-lg" />
        <div className="shimmer-loader h-4 w-full rounded-full opacity-70" />
        <div className="shimmer-loader h-4 w-4/5 rounded-full opacity-70" />
      </div>
      <div className="flex gap-4">
        {[...Array(5)].map((_, i) => (
          <div key={i} className="flex flex-col items-center gap-3">
            <div className="shimmer-loader w-16 h-16 rounded-xl" />
            <div className="shimmer-loader h-2.5 w-10 rounded-full" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-5">
        {[...Array(10)].map((_, i) => <SkeletonCard key={i} />)}
      </div>
    </div>
  )
}

// ─── Backend Status Badge ─────────────────────────────────────────────────────
function BackendStatus({ status, datasetCount }) {
  if (status === 'checking') {
    return (
      <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-zinc-900/60 border border-zinc-800 text-zinc-500 text-[10px] font-medium">
        <span className="w-1.5 h-1.5 rounded-full bg-zinc-500 animate-pulse" />
        Connecting…
      </div>
    )
  }
  if (status === 'online') {
    return (
      <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-950/40 border border-emerald-800/40 text-emerald-400 text-[10px] font-medium">
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
        Model Online
        {datasetCount > 0 && (
          <span className="ml-1 text-emerald-600">· {datasetCount.toLocaleString()} brands</span>
        )}
      </div>
    )
  }
  return (
    <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-red-950/30 border border-red-800/30 text-red-400 text-[10px] font-medium">
      <span className="w-1.5 h-1.5 rounded-full bg-red-400" />
      Backend Offline — run python app.py
    </div>
  )
}

// ─── Accuracy Panel ───────────────────────────────────────────────────────────
function AccuracyPanel({ result }) {
  if (!result) return null

  const overall   = result.accuracy_score   ?? 0
  const datasetAcc = result.dataset_accuracy ?? 0
  const apiAcc     = result.api_accuracy     ?? 0
  const avgConf    = result.avg_confidence   ?? 0
  const signals    = result.cv_signals       ?? {}
  const dsCount    = result.dataset_count    ?? 0
  const apiCount   = result.api_count        ?? 0

  const overallColor  = overall  >= 70 ? '#34d399' : overall  >= 40 ? '#fbbf24' : '#f87171'
  const confColor     = avgConf  >= 0.7 ? '#34d399' : avgConf >= 0.4 ? '#fbbf24' : '#f87171'

  const signalEntries = Object.entries(signals).sort((a, b) => b[1] - a[1])

  return (
    <div className="premium-card p-6">
      <div className="flex items-center gap-2 mb-5">
        <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-indigo-400" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
        </svg>
        <h3 className="text-sm font-semibold text-white">Recognition Accuracy</h3>
        {result.brand_category && (
          <span className="ml-auto text-[10px] px-2 py-0.5 rounded-full border border-indigo-800/50 bg-indigo-950/30 text-indigo-400 font-medium uppercase tracking-wider">
            {result.brand_category}
          </span>
        )}
      </div>

      {/* ── Metric cards ── */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-5">
        {/* Overall accuracy */}
        <div className="rounded-xl p-4 bg-zinc-900/60 border border-zinc-800 flex flex-col gap-1">
          <span className="text-[10px] text-zinc-500 uppercase tracking-widest font-semibold">Overall Accuracy</span>
          <span className="text-3xl font-bold font-mono" style={{ color: overallColor }}>{overall}%</span>
          <span className="text-[10px] text-zinc-600">{result.verified_count} verified</span>
        </div>
        {/* Dataset accuracy */}
        <div className="rounded-xl p-4 bg-zinc-900/60 border border-zinc-800 flex flex-col gap-1">
          <span className="text-[10px] text-zinc-500 uppercase tracking-widest font-semibold">Dataset Match</span>
          <span className="text-3xl font-bold font-mono text-emerald-400">{datasetAcc}%</span>
          <span className="text-[10px] text-zinc-600">{dsCount} from LogoDet-3K</span>
        </div>
        {/* API accuracy */}
        <div className="rounded-xl p-4 bg-zinc-900/60 border border-zinc-800 flex flex-col gap-1">
          <span className="text-[10px] text-zinc-500 uppercase tracking-widest font-semibold">API Fallback</span>
          <span className="text-3xl font-bold font-mono text-blue-400">{apiAcc}%</span>
          <span className="text-[10px] text-zinc-600">{apiCount} from web</span>
        </div>
        {/* Avg confidence */}
        <div className="rounded-xl p-4 bg-zinc-900/60 border border-zinc-800 flex flex-col gap-1">
          <span className="text-[10px] text-zinc-500 uppercase tracking-widest font-semibold">Avg Confidence</span>
          <span className="text-3xl font-bold font-mono" style={{ color: confColor }}>
            {Math.round(avgConf * 100)}%
          </span>
          <span className="text-[10px] text-zinc-600">CV score mean</span>
        </div>
      </div>

      {/* ── Progress bar ── */}
      <div className="mb-5">
        <div className="flex justify-between text-[10px] text-zinc-500 mb-1.5">
          <span>Dataset ({dsCount})</span>
          <span>API ({apiCount})</span>
          <span>Rejected ({result.rejected_count ?? 0})</span>
        </div>
        <div className="h-2 rounded-full bg-zinc-800 overflow-hidden flex">
          <div
            className="h-full bg-gradient-to-r from-emerald-600 to-emerald-400 transition-all duration-700"
            style={{ width: `${datasetAcc}%` }}
          />
          <div
            className="h-full bg-gradient-to-r from-blue-600 to-blue-400 transition-all duration-700"
            style={{ width: `${apiAcc}%` }}
          />
        </div>
        <div className="flex gap-3 mt-1.5">
          <span className="flex items-center gap-1 text-[9px] text-zinc-500">
            <span className="w-2 h-2 rounded-full bg-emerald-500 inline-block" /> LogoDet-3K
          </span>
          <span className="flex items-center gap-1 text-[9px] text-zinc-500">
            <span className="w-2 h-2 rounded-full bg-blue-500 inline-block" /> API
          </span>
        </div>
      </div>

      {/* ── CV Signals ── */}
      {signalEntries.length > 0 && (
        <div>
          <div className="text-[10px] text-zinc-600 uppercase tracking-widest mb-2 font-semibold">Active CV Signals</div>
          <div className="flex flex-wrap gap-2">
            {signalEntries.map(([sig, count]) => (
              <span
                key={sig}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[10px] font-bold font-mono border bg-emerald-950/20 border-emerald-800/30 text-emerald-400"
              >
                {sig}
                <span className="bg-emerald-800/30 text-emerald-300 rounded px-1">{count}</span>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

// ─── Popular brands from the dataset ─────────────────────────────────────────
const POPULAR = [
  'Nike', 'BMW', "McDonald's", 'Starbucks',
  'Coca-Cola', 'Adidas', 'Apple', 'Sony',
  'Heineken', 'Pepsi', 'Toyota', 'Nestle',
]

// ─── Main App ─────────────────────────────────────────────────────────────────
export default function App() {
  const [loading, setLoading]             = useState(false)
  const [error, setError]                 = useState(null)
  const [result, setResult]               = useState(null)
  const [lastQuery, setLastQuery]         = useState('')
  const [activeTab, setActiveTab]         = useState('search')   // 'search' | 'upload'
  const [backendStatus, setBackendStatus] = useState('checking')
  const [datasetCount, setDatasetCount]   = useState(0)

  // ── Backend health check ────────────────────────────────────────────────────
  useEffect(() => {
    const check = async () => {
      try {
        const res = await axios.get('/health', { timeout: 4000 })
        if (res.data?.status === 'ok') {
          setBackendStatus('online')
          setDatasetCount((res.data.dataset_brands ?? 0) + (res.data.api_brands ?? 0))
        } else {
          setBackendStatus('offline')
        }
      } catch {
        setBackendStatus('offline')
      }
    }
    check()
    const interval = setInterval(check, 15000)
    return () => clearInterval(interval)
  }, [])

  const handleSearch = useCallback(async (brand) => {
    setLoading(true)
    setError(null)
    setResult(null)
    setLastQuery(brand)
    setActiveTab('search')

    try {
      const { data } = await axios.get('/search', { params: { brand } })

      // Enrich with Simple Icons SVG
      const icon = getSimpleIcon(brand)
      const svgImages = []
      let simpleIconHex = null

      if (icon) {
        simpleIconHex = `#${icon.hex}`
        const coloured = icon.svg.replace('<svg ', `<svg fill="#${icon.hex}" `)
        svgImages.push({
          type: 'svg',
          source: 'Simple Icons',
          url: `data:image/svg+xml,${encodeURIComponent(coloured)}`,
          svgContent: coloured,
          brandColor: `#${icon.hex}`,
          caption: icon.title,
        })
      }

      setResult({ ...data, images: [...svgImages, ...data.images], simpleIconHex })
    } catch (err) {
      const msg =
        err?.response?.data?.error ||
        err?.message ||
        'Something went wrong. Make sure the backend is running on http://localhost:5000.'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }, [])

  const icon = result ? getSimpleIcon(lastQuery) : null

  return (
    <div className="relative min-h-screen overflow-x-hidden selection:bg-white/20">
      <div className="relative z-10 max-w-6xl mx-auto px-5 sm:px-8 py-16">

        {/* ── Hero header ──────────────────────────────────────────────────── */}
        <header className="text-center mb-12 animate-fade-in">
          <div className="flex justify-center mb-4">
            <BackendStatus status={backendStatus} datasetCount={datasetCount} />
          </div>
          <div className="inline-flex items-center gap-2.5 px-3 py-1.5 rounded-full border border-zinc-800 bg-zinc-900/50 text-zinc-400 text-[11px] font-medium mb-8 tracking-widest uppercase">
            <span className="w-1.5 h-1.5 rounded-full bg-violet-400 animate-pulse" />
            LogoDet-3K Dataset · CV-Verified · Brand Recognition
          </div>
          <h1 className="text-5xl sm:text-6xl md:text-7xl font-semibold mb-6 tracking-tight text-white leading-tight">
            Brand <span className="text-zinc-600">Recognition</span>
          </h1>
          <p className="text-zinc-400 text-lg sm:text-xl max-w-2xl mx-auto font-light leading-relaxed">
            Search any brand to retrieve its logo — every image is CV-verified using SIFT, ORB, Template Matching and pHash against the LogoDet-3K dataset.
          </p>
        </header>

        {/* ── Tab switcher ──────────────────────────────────────────────────── */}
        <div className="flex justify-center mb-10 animate-fade-in-delayed">
          <div className="inline-flex p-1 bg-zinc-900/60 border border-zinc-800 rounded-xl gap-1">
            <button
              id="tab-search"
              onClick={() => setActiveTab('search')}
              className={`px-6 py-2 rounded-lg text-sm font-semibold transition-all duration-200 flex items-center gap-2 ${
                activeTab === 'search'
                  ? 'bg-white text-zinc-900 shadow-sm'
                  : 'text-zinc-400 hover:text-white'
              }`}
            >
              <svg width="15" height="15" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                <circle cx="11" cy="11" r="8" />
                <path d="m21 21-4.35-4.35" strokeLinecap="round" />
              </svg>
              Brand Search
            </button>
            <button
              id="tab-upload"
              onClick={() => setActiveTab('upload')}
              className={`px-6 py-2 rounded-lg text-sm font-semibold transition-all duration-200 flex items-center gap-2 ${
                activeTab === 'upload'
                  ? 'bg-white text-zinc-900 shadow-sm'
                  : 'text-zinc-400 hover:text-white'
              }`}
            >
              <svg width="15" height="15" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
              </svg>
              Test an Image
            </button>
          </div>
        </div>

        {/* ══════════════ SEARCH TAB ══════════════ */}
        {activeTab === 'search' && (
          <div>
            {/* Search bar */}
            <div className="mb-10 animate-fade-in-delayed">
              <SearchBar onSearch={handleSearch} loading={loading} />
            </div>

            {/* Quick-search chips */}
            {!result && !loading && (
              <div className="flex flex-wrap justify-center gap-2.5 mb-16 animate-fade-in-delayed" style={{ animationDelay: '0.2s' }}>
                {POPULAR.map((b) => (
                  <button
                    key={b}
                    id={`quick-${b.toLowerCase().replace(/[^a-z0-9]/g, '')}`}
                    onClick={() => handleSearch(b)}
                    className="px-4 py-1.5 rounded-full text-sm font-medium border border-zinc-800/80 bg-zinc-900/40 text-zinc-400 hover:text-white hover:border-zinc-600 hover:bg-zinc-800/80 transition-all duration-200 focus:outline-none focus:ring-2 focus:ring-white/20"
                  >
                    {b}
                  </button>
                ))}
              </div>
            )}

            {/* Error */}
            {error && (
              <div className="premium-card p-5 border-red-900/30 bg-red-950/20 text-red-400 flex gap-3 items-start mb-10 animate-fade-in">
                <svg width="20" height="20" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} className="shrink-0 mt-0.5">
                  <circle cx="12" cy="12" r="10" />
                  <path d="M12 8v4m0 4h.01" strokeLinecap="round" />
                </svg>
                <span className="text-sm font-medium">{error}</span>
              </div>
            )}

            {/* Loading skeleton */}
            {loading && <LoadingSkeleton />}

            {/* Results */}
            {result && !loading && (
              <div className="space-y-6 animate-fade-in">

                {/* Brand header card */}
                <div className="premium-card p-8 flex flex-col sm:flex-row gap-8 items-start">
                  {icon ? (
                    <div
                      className="shrink-0 w-24 h-24 rounded-2xl flex items-center justify-center p-5 shadow-inner border border-white/5"
                      style={{ background: `#${icon.hex}15` }}
                    >
                      <div
                        className="w-full h-full"
                        dangerouslySetInnerHTML={{ __html: icon.svg.replace('<svg ', `<svg fill="#${icon.hex}" `) }}
                      />
                    </div>
                  ) : result.reference_logo_url && (
                    <div className="shrink-0 w-24 h-24 rounded-2xl overflow-hidden border border-zinc-800 bg-zinc-900/50 flex items-center justify-center">
                      <img
                        src={result.reference_logo_url}
                        alt={`${result.brand} logo`}
                        className="w-full h-full object-contain p-2"
                        onError={e => { e.target.style.display = 'none' }}
                      />
                    </div>
                  )}

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-3 flex-wrap mb-3">
                      <h2 className="text-3xl font-semibold text-white tracking-tight">{result.brand}</h2>

                      {/* Category badge */}
                      {result.brand_category && (
                        <span className="text-xs px-2.5 py-1 rounded-md border border-indigo-800/40 bg-indigo-950/30 text-indigo-400 font-medium">
                          {result.brand_category}
                        </span>
                      )}

                      {/* Brand colour hex */}
                      {result.simpleIconHex && (
                        <span
                          className="text-xs font-mono px-2.5 py-1 rounded-md border"
                          style={{
                            background: `${result.simpleIconHex}15`,
                            borderColor: `${result.simpleIconHex}30`,
                            color: result.simpleIconHex,
                          }}
                        >
                          {result.simpleIconHex.toUpperCase()}
                        </span>
                      )}

                      {/* pHash */}
                      {result.similarity_hash && (
                        <span className="text-xs text-zinc-400 font-mono bg-zinc-900/80 px-2.5 py-1 rounded-md border border-zinc-800">
                          pHash: {result.similarity_hash}
                        </span>
                      )}

                      {/* Verified count */}
                      {result.verified_count !== undefined && (
                        <span className="text-xs font-mono bg-emerald-950/40 text-emerald-400 px-2.5 py-1 rounded-md border border-emerald-800/40 flex items-center gap-1">
                          <svg width="11" height="11" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                          </svg>
                          {result.verified_count} verified
                        </span>
                      )}

                      {/* Accuracy */}
                      {result.accuracy_score !== undefined && (
                        <span className="text-xs font-mono bg-violet-950/40 text-violet-400 px-2.5 py-1 rounded-md border border-violet-800/40 flex items-center gap-1">
                          🎯 {result.accuracy_score}% accuracy
                        </span>
                      )}
                    </div>

                    {result.description ? (
                      <p className="text-[15px] text-zinc-400 leading-relaxed max-w-3xl">{result.description}</p>
                    ) : (
                      <p className="text-[15px] text-zinc-600 italic">No Wikipedia description found.</p>
                    )}
                  </div>
                </div>

                {/* Accuracy panel */}
                <AccuracyPanel result={result} />

                {/* Color swatches */}
                <div className="premium-card p-8">
                  <ColorSwatches colors={result.colors} simpleIconColor={result.simpleIconHex} />
                </div>

                {/* Dataset Images Grid */}
                {(() => {
                  const datasetImgs = result.images.filter(img => img.source === "LogoDet-3K Dataset" || img.source === "Dataset Cache")
                  return (
                    <div className="premium-card p-8">
                      <h3 className="text-xl font-medium text-white mb-2 flex items-center gap-2">
                        <span className="w-3 h-3 rounded-full bg-emerald-500 inline-block shadow-[0_0_10px_rgba(16,185,129,0.5)]"></span>
                        LogoDet-3K Dataset Matches
                      </h3>
                      <p className="text-zinc-400 text-sm mb-6">High-confidence pristine images pulled directly from the local LogoDet-3K cache.</p>
                      
                      {datasetImgs.length > 0 ? (
                        <ImageGrid images={datasetImgs} brandName={result.brand} />
                      ) : (
                        <div className="p-6 text-center border border-dashed border-zinc-800 rounded-xl bg-zinc-900/30 text-zinc-500">
                          No exact matches found in the LogoDet-3K dataset for '{result.brand}'. Falling back to Web APIs.
                        </div>
                      )}
                    </div>
                  )
                })()}

                {/* API Images Grid */}
                {(() => {
                  const apiImgs = result.images.filter(img => img.source !== "LogoDet-3K Dataset" && img.source !== "Dataset Cache")
                  return (
                    <div className="premium-card p-8">
                      <h3 className="text-xl font-medium text-white mb-2 flex items-center gap-2">
                        <span className="w-3 h-3 rounded-full bg-blue-500 inline-block shadow-[0_0_10px_rgba(59,130,246,0.5)]"></span>
                        Web API Computer Vision Matches
                      </h3>
                      <p className="text-zinc-400 text-sm mb-6">Images scraped from DuckDuckGo, Wikipedia, and Openverse that dynamically passed the CV validation engine.</p>
                      
                      {apiImgs.length > 0 ? (
                        <ImageGrid images={apiImgs} categoryStats={result.category_counts} brandName={result.brand} />
                      ) : (
                        <div className="p-6 text-center border border-dashed border-zinc-800 rounded-xl bg-zinc-900/30 text-zinc-500">
                          Dataset results were sufficient, or no high-confidence Web API matches passed the CV engine.
                        </div>
                      )}
                    </div>
                  )
                })()}

                {/* Raw API Images (Unverified) */}
                {result.api_raw_images && result.api_raw_images.length > 0 && (
                  <div className="premium-card p-8">
                    <h3 className="text-xl font-medium text-white mb-4">Raw API Fetched Results</h3>
                    <p className="text-zinc-400 text-sm mb-6">These are the unverified images fetched from external APIs (DuckDuckGo, Wikipedia, Openverse) before Computer Vision filtering.</p>
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                      {result.api_raw_images.map((img, i) => (
                        <div key={i} className="flex flex-col items-center bg-zinc-900/50 p-2 rounded-lg border border-zinc-800">
                          <div className="w-full h-24 flex items-center justify-center mb-2">
                            <img src={img.url} alt={img.caption || `API result ${i}`} className="max-w-full max-h-full object-contain" onError={(e) => e.target.style.display='none'} />
                          </div>
                          <span className="text-[10px] text-zinc-500 truncate w-full text-center">{img.source}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Image Upload Tester — shown inline after search results */}
                <ImageUploadTester brand={result.brand} />
              </div>
            )}

            {/* Empty state */}
            {!result && !loading && !error && (
              <div className="text-center py-24 text-zinc-600 animate-fade-in-delayed" style={{ animationDelay: '0.4s' }}>
                <div className="text-5xl mb-6 opacity-30">◎</div>
                <p className="text-lg font-medium text-zinc-400">Ready to recognise</p>
                <p className="text-sm mt-2 opacity-60">Search a brand to detect its logo patterns</p>
              </div>
            )}
          </div>
        )}

        {/* ══════════════ UPLOAD TAB ══════════════ */}
        {activeTab === 'upload' && (
          <div className="animate-fade-in">
            <StandaloneUploadTester lastSearchedBrand={lastQuery} />
          </div>
        )}

        {/* Footer */}
        <footer className="mt-32 text-center text-xs text-zinc-600 font-medium space-y-2 pb-8">
          <p>Powered by OpenCV · SIFT · ORB · Template Matching · Clearbit · Wikipedia · Wikimedia Commons</p>
          <p className="text-zinc-700">LogoDet-3K Dataset · Every result is CV-verified — no random keyword images.</p>
        </footer>
      </div>
    </div>
  )
}

// ─── Standalone Upload Tester (without searching first) ──────────────────────
function StandaloneUploadTester({ lastSearchedBrand }) {
  const [brand, setBrand]           = useState(lastSearchedBrand || '')
  const [inputBrand, setInputBrand] = useState(lastSearchedBrand || '')

  const handleBrandSubmit = (e) => {
    e.preventDefault()
    if (inputBrand.trim()) setBrand(inputBrand.trim())
  }

  return (
    <div className="space-y-6">
      <div className="premium-card p-6">
        <h2 className="text-lg font-semibold text-white mb-1 flex items-center gap-2">
          <svg width="18" height="18" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-violet-400" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
          </svg>
          Test an Image
        </h2>
        <p className="text-zinc-500 text-sm mb-5">
          Enter a brand name and upload an image to verify if it contains the brand logo using CV pattern detection (SIFT · ORB · Template Matching · pHash).
        </p>

        <form onSubmit={handleBrandSubmit} className="flex gap-3">
          <input
            id="upload-brand-input"
            type="text"
            value={inputBrand}
            onChange={e => setInputBrand(e.target.value)}
            placeholder="Enter brand name — Nike, BMW, Starbucks, Coca-Cola…"
            className="flex-1 rounded-xl border border-zinc-800 bg-zinc-900/50 py-3 px-5 text-zinc-100 placeholder-zinc-600 font-medium outline-none focus:border-zinc-500 transition-all"
          />
          <button
            id="upload-brand-set-button"
            type="submit"
            disabled={!inputBrand.trim()}
            className="btn-primary px-6 py-3 disabled:opacity-40"
          >
            Set Brand
          </button>
        </form>

        {brand && (
          <div className="mt-3 flex items-center gap-2">
            <span className="text-xs text-zinc-500">Testing against:</span>
            <span className="text-xs font-semibold text-violet-400 bg-violet-950/30 border border-violet-800/30 px-2.5 py-1 rounded-md">
              {brand}
            </span>
          </div>
        )}
      </div>

      {brand ? (
        <ImageUploadTester brand={brand} />
      ) : (
        <div className="premium-card p-16 text-center">
          <div className="text-4xl mb-4 opacity-20">◎</div>
          <p className="text-zinc-500 text-base">Set a brand name above to start testing images</p>
          <p className="text-zinc-600 text-sm mt-1">The algorithm will compare your image against verified reference logos</p>
        </div>
      )}
    </div>
  )
}
