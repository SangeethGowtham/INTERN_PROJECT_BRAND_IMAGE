import { useState, useRef, useEffect, useCallback } from 'react'
import axios from 'axios'
import VisualizerModal from './VisualizerModal'
import ScoreRing from './ScoreRing'

// ─── Verdict badge ────────────────────────────────────────────────────────────
function VerdictBadge({ isMatch, confidence }) {
  if (isMatch) {
    return (
      <div className="flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-950/30 border border-emerald-700/40">
        <div className="w-8 h-8 rounded-full bg-emerald-500/20 flex items-center justify-center">
          <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-emerald-400" strokeWidth={3}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
          </svg>
        </div>
        <div>
          <div className="text-emerald-300 font-bold text-base leading-tight">✓ Logo Detected</div>
          <div className="text-emerald-600 text-xs">
            {confidence >= 0.8 ? 'Very high confidence match' : confidence >= 0.6 ? 'High confidence match' : 'Moderate confidence match'}
          </div>
        </div>
      </div>
    )
  }
  return (
    <div className="flex items-center gap-2 px-4 py-2 rounded-xl bg-red-950/30 border border-red-700/40">
      <div className="w-8 h-8 rounded-full bg-red-500/20 flex items-center justify-center">
        <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-red-400" strokeWidth={3}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
        </svg>
      </div>
      <div>
        <div className="text-red-300 font-bold text-base leading-tight">✗ Not Detected</div>
        <div className="text-red-600 text-xs">
          {confidence >= 0.3 ? 'Low confidence — logo may be partially visible' : 'Below all CV thresholds'}
        </div>
      </div>
    </div>
  )
}

// ─── CV metric grid ───────────────────────────────────────────────────────────
function MetricGrid({ details }) {
  if (!details) return null
  const metrics = [
    {
      label: 'SIFT',
      value: `${details.sift_score ?? 0} pts`,
      pass: details.is_sift_match,
      desc: 'Feature point matches (RANSAC filtered)',
    },
    {
      label: 'Template',
      value: details.template_score != null ? `${(details.template_score * 100).toFixed(0)}%` : '—',
      pass: details.is_template_match,
      desc: 'Normalized cross-correlation',
    },
    {
      label: 'ORB',
      value: `${details.orb_score ?? 0} pts`,
      pass: details.is_orb_match,
      desc: 'Binary feature descriptor matches',
    },
    {
      label: 'Shape',
      value: details.shape_score != null ? `${(details.shape_score * 100).toFixed(0)}%` : '—',
      pass: details.is_shape_match,
      desc: 'Aspect ratio & edge density',
    },
    {
      label: 'Color',
      value: details.color_score != null ? `${(details.color_score * 100).toFixed(0)}%` : '—',
      pass: details.color_score >= 0.5,
      desc: 'Histogram similarity',
    },
    {
      label: 'OCR',
      value: details.text_detected ? 'Found' : 'None',
      pass: details.text_detected,
      desc: 'Brand name text detected in image',
    },
    {
      label: 'pHash',
      value: details.is_phash_match ? 'Match' : 'No',
      pass: details.is_phash_match,
      desc: 'Perceptual hash similarity',
    },
  ]

  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
      {metrics.map(({ label, value, pass, desc }) => (
        <div
          key={label}
          title={desc}
          className={`rounded-lg p-3 border flex flex-col gap-1 cursor-help transition-colors
            ${pass
              ? 'bg-emerald-950/20 border-emerald-800/30 hover:bg-emerald-950/30'
              : 'bg-zinc-900/40 border-zinc-800/50 hover:bg-zinc-800/30'
            }`}
        >
          <div className="flex items-center justify-between">
            <span className={`text-[9px] font-bold uppercase tracking-widest ${pass ? 'text-emerald-500' : 'text-zinc-600'}`}>
              {label}
            </span>
            {pass ? (
              <svg width="10" height="10" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-emerald-400" strokeWidth={3}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
              </svg>
            ) : (
              <svg width="10" height="10" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-zinc-700" strokeWidth={3}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            )}
          </div>
          <span className={`text-sm font-bold font-mono ${pass ? 'text-emerald-300' : 'text-zinc-500'}`}>
            {value}
          </span>
        </div>
      ))}
    </div>
  )
}

// ─── Main component ───────────────────────────────────────────────────────────
export default function ImageUploadTester({ brand }) {
  // Reference Image State
  const [referenceImage, setReferenceImage]         = useState(null)
  const [referencePreviewUrl, setReferencePreviewUrl] = useState(null)
  const referenceInputRef = useRef(null)

  // Test Frames State
  const [selectedImages, setSelectedImages] = useState([])
  const [previewUrls, setPreviewUrls]       = useState([])
  const fileInputRef = useRef(null)

  const [loading, setLoading]     = useState(false)
  const [results, setResults]     = useState([])
  const [error, setError]         = useState(null)
  const [dragging, setDragging]   = useState(false)

  const [visualizerOpen, setVisualizerOpen]   = useState(false)
  const [activeViz, setActiveViz]             = useState('sift')   // 'sift' | 'canny'
  const [visualizerImage, setVisualizerImage] = useState(null)

  // ── Verify handler ────────────────────────────────────────────────────────
  const handleVerify = useCallback(async () => {
    if (!selectedImages.length || !brand) return

    setLoading(true)
    setError(null)
    setResults([])

    const formData = new FormData()
    formData.append('brand', brand)

    if (referenceImage) {
      formData.append('reference_image', referenceImage)
    }

    selectedImages.forEach(file => {
      formData.append('images', file)
    })

    try {
      const { data } = await axios.post('/verify_upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 120000,
      })
      setResults(data.results || [])
      setActiveViz('sift')
    } catch (err) {
      const msg = err?.response?.data?.error || err?.message || 'Verification failed. Is the backend running?'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }, [selectedImages, referenceImage, brand])

  // ── Enter key triggers verify ─────────────────────────────────────────────
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Enter' && selectedImages.length > 0 && brand && !loading) handleVerify()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selectedImages, brand, loading, handleVerify])

  // ── File selection helpers for Test Frames ──────────────────────────────
  const addFiles = (files) => {
    if (!files || !files.length) return
    const newFiles = Array.from(files).filter(f => f.type.startsWith('image/'))
    if (!newFiles.length) return

    setSelectedImages(prev => [...prev, ...newFiles])
    setPreviewUrls(prev => [...prev, ...newFiles.map(f => URL.createObjectURL(f))])
    setResults([])
    setError(null)
  }

  const handleFileInput   = (e) => addFiles(e.target.files)
  const handleDragOver    = (e) => { e.preventDefault(); setDragging(true) }
  const handleDragLeave   = ()  => setDragging(false)
  const handleDrop        = (e) => {
    e.preventDefault()
    setDragging(false)
    addFiles(e.dataTransfer.files)
  }

  const removeImage = (index) => {
    setSelectedImages(prev => prev.filter((_, i) => i !== index))
    setPreviewUrls(prev => prev.filter((_, i) => i !== index))
  }

  // ── File selection helpers for Reference Image ──────────────────────────
  const handleReferenceInput = (e) => {
    const file = e.target.files?.[0]
    if (file && file.type.startsWith('image/')) {
      setReferenceImage(file)
      setReferencePreviewUrl(URL.createObjectURL(file))
      setResults([])
      setError(null)
    }
  }

  const removeReferenceImage = () => {
    setReferenceImage(null)
    setReferencePreviewUrl(null)
    if (referenceInputRef.current) referenceInputRef.current.value = ''
  }

  const reset = () => {
    setSelectedImages([])
    setPreviewUrls([])
    setReferenceImage(null)
    setReferencePreviewUrl(null)
    setResults([])
    setError(null)
    if (fileInputRef.current) fileInputRef.current.value = ''
    if (referenceInputRef.current) referenceInputRef.current.value = ''
  }

  // Summary stats
  const matchCount = results.filter(r => r.is_match).length
  const totalCount = results.filter(r => !r.error).length
  const avgConf    = totalCount > 0
    ? (results.filter(r => !r.error).reduce((s, r) => s + (r.confidence || 0), 0) / totalCount)
    : 0

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="premium-card p-8 mt-6">
      {/* Header */}
      <div className="mb-6 flex items-start justify-between">
        <div>
          <h2 className="text-xl font-semibold text-white tracking-tight flex items-center gap-2">
            <svg width="18" height="18" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-violet-400" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            Brand Logo Detector
            {brand && (
              <span className="text-sm font-normal text-zinc-400">
                — detecting <span className="text-white font-semibold">{brand}</span>
              </span>
            )}
          </h2>
          <p className="text-sm text-zinc-500 mt-1">
            Upload images to verify if they contain the {brand || 'selected brand'} logo using SIFT, ORB, Template Matching & pHash.
            {!referenceImage && ' Leave reference blank to auto-fetch from backend.'}
          </p>
        </div>
        {(selectedImages.length > 0 || referenceImage) && (
          <button onClick={reset} className="text-zinc-500 hover:text-zinc-300 transition-colors text-xs border border-zinc-800 px-3 py-1.5 rounded-lg shrink-0">
            Clear All
          </button>
        )}
      </div>

      <div className="flex flex-col lg:flex-row gap-8">

        {/* ── Left: Upload zone ──────────────────────────────────────────── */}
        <div className="flex-1 flex flex-col gap-5">

          {/* Custom Reference Image Upload */}
          <div className="bg-zinc-900/50 border border-zinc-800 rounded-xl p-5">
            <h3 className="text-sm font-semibold text-zinc-300 mb-3 flex items-center gap-2">
              <svg width="14" height="14" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-blue-400" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M5 3v4M3 5h4M6 17v4m-2-2h4m5-16l2.286 6.857L21 12l-5.714 2.143L13 21l-2.286-6.857L5 12l5.714-2.143L13 3z" />
              </svg>
              Custom Reference Logo
              <span className="text-zinc-600 text-[10px] font-normal ml-1">(optional — auto-fetched if blank)</span>
            </h3>

            {!referencePreviewUrl ? (
              <div
                className="border border-dashed border-zinc-700/50 hover:border-blue-500/40 bg-zinc-900/30 rounded-lg p-5 flex flex-col items-center justify-center text-center cursor-pointer transition-all group"
                onClick={() => referenceInputRef.current?.click()}
              >
                <svg width="24" height="24" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-zinc-600 group-hover:text-blue-400 transition-colors mb-2" strokeWidth={1.5}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
                </svg>
                <p className="text-zinc-400 text-xs">Upload a custom reference logo</p>
                <p className="text-zinc-600 text-[10px] mt-0.5">Overrides the auto-fetched logo</p>
              </div>
            ) : (
              <div className="relative rounded-lg overflow-hidden border border-zinc-800 bg-zinc-900 h-32 flex items-center justify-center">
                <img src={referencePreviewUrl} alt="Reference" className="max-w-full max-h-full object-contain p-2" />
                <button onClick={removeReferenceImage}
                        className="absolute top-2 right-2 bg-black/70 hover:bg-black text-white p-1.5 rounded-full backdrop-blur transition-all">
                  <svg width="12" height="12" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
            )}
            <input type="file" ref={referenceInputRef} onChange={handleReferenceInput} className="hidden" accept="image/*" />
          </div>

          {/* Test Frames Upload */}
          <div>
            <h3 className="text-sm font-semibold text-zinc-300 mb-3 flex items-center gap-2">
              <svg width="14" height="14" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="text-amber-400" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
              Images to Test
              {selectedImages.length > 0 && (
                <span className="text-zinc-500 font-normal text-[10px]">{selectedImages.length} selected</span>
              )}
            </h3>

            <div
              className={`border-2 border-dashed rounded-xl p-10 flex flex-col items-center justify-center text-center cursor-pointer transition-all
                ${dragging ? 'border-amber-400/60 bg-amber-900/10' : 'border-zinc-700/50 hover:border-zinc-500 bg-zinc-900/30'}`}
              onClick={() => fileInputRef.current?.click()}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
            >
              <svg width="32" height="32" fill="none" viewBox="0 0 24 24" stroke="currentColor"
                   className={`mb-3 transition-colors ${dragging ? 'text-amber-400' : 'text-zinc-500'}`}>
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                      d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
              </svg>
              <p className={`text-sm font-medium mb-1 transition-colors ${dragging ? 'text-amber-300' : 'text-zinc-300'}`}>
                {dragging ? 'Drop images here!' : 'Click to upload or drag & drop'}
              </p>
              <p className="text-zinc-600 text-xs">PNG, JPG, WebP supported · Multiple files OK</p>
            </div>

            <input type="file" ref={fileInputRef} onChange={handleFileInput}
                   className="hidden" accept="image/*" multiple />

            {previewUrls.length > 0 && (
              <div className="grid grid-cols-3 gap-2 mt-3">
                {previewUrls.map((url, i) => (
                  <div key={i} className="relative rounded-lg overflow-hidden border border-zinc-800 bg-zinc-900 aspect-square flex items-center justify-center">
                    <img src={url} alt={`Preview ${i}`} className="w-full h-full object-cover opacity-80 hover:opacity-100 transition-opacity" />
                    <button onClick={() => removeImage(i)}
                            className="absolute top-1.5 right-1.5 bg-black/70 hover:bg-black text-white p-1 rounded-full backdrop-blur transition-all">
                      <svg width="10" height="10" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                      </svg>
                    </button>
                    <div className="absolute bottom-1 left-1 bg-black/70 text-zinc-400 text-[8px] px-1.5 py-0.5 rounded backdrop-blur font-mono truncate max-w-[85%]">
                      {selectedImages[i]?.name}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {previewUrls.length > 0 && (
            <button
              id="verify-frames-button"
              onClick={() => handleVerify()}
              disabled={loading || !brand}
              className="w-full bg-white hover:bg-zinc-200 text-zinc-900 font-semibold py-3.5 px-4 rounded-xl transition-colors disabled:opacity-40 disabled:cursor-not-allowed flex justify-center items-center gap-2 shadow-lg shadow-white/5"
            >
              {loading ? (
                <>
                  <span className="w-4 h-4 rounded-full border-2 border-zinc-900/30 border-t-zinc-900 animate-spin" />
                  Detecting logos in {selectedImages.length} image{selectedImages.length !== 1 ? 's' : ''}…
                </>
              ) : (
                <>
                  <svg width="16" height="16" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                  </svg>
                  Run Brand Detection ({selectedImages.length} image{selectedImages.length !== 1 ? 's' : ''})
                </>
              )}
            </button>
          )}

          {!brand && previewUrls.length > 0 && (
            <p className="text-amber-400 text-xs text-center -mt-2">
              ⚠ Set a brand name first before running detection
            </p>
          )}
        </div>

        {/* ── Right: Results ─────────────────────────────────────────────── */}
        <div className="flex-1 flex flex-col justify-start min-h-[280px]">

          {/* Error */}
          {error && (
            <div className="p-4 rounded-xl bg-red-950/30 border border-red-900/50 text-red-400 text-sm flex items-start gap-2 mb-4">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" className="shrink-0 mt-0.5">
                <circle cx="12" cy="12" r="10" strokeWidth={2}/>
                <path d="M12 8v4m0 4h.01" strokeLinecap="round" strokeWidth={2}/>
              </svg>
              {error}
            </div>
          )}

          {/* Idle */}
          {!results.length && !error && !loading && (
            <div className="text-center text-zinc-600 flex flex-col items-center justify-center h-full gap-4 bg-zinc-900/20 rounded-xl border border-zinc-800/50 border-dashed p-10">
              <div className="w-16 h-16 rounded-full border-2 border-zinc-800 flex items-center justify-center">
                <svg width="28" height="28" fill="none" viewBox="0 0 24 24" stroke="currentColor" className="opacity-20">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                        d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
              </div>
              <div>
                <p className="text-sm text-zinc-500 font-medium">Verification results appear here</p>
                <p className="text-xs text-zinc-600 mt-1">Upload images and click "Run CV Verification"</p>
              </div>
            </div>
          )}

          {/* Loading pulse */}
          {loading && (
            <div className="flex flex-col gap-4 animate-pulse">
              <div className="h-24 bg-zinc-800/50 rounded-xl" />
              <div className="h-20 bg-zinc-800/50 rounded-xl" />
              <div className="h-32 bg-zinc-800/50 rounded-xl" />
            </div>
          )}

          {/* ── Result cards ──────────────────────────────────────────────── */}
          {!loading && results.length > 0 && (
            <div className="flex flex-col gap-6">

              {/* Summary bar */}
              <div className="flex items-center gap-4 p-4 rounded-xl border border-zinc-800 bg-zinc-900/50">
                <div className="text-center">
                  <div className="text-2xl font-bold text-white">{matchCount}/{totalCount}</div>
                  <div className="text-[10px] text-zinc-500 uppercase tracking-wider">Detected</div>
                </div>
                <div className="flex-1 h-2 bg-zinc-800 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-violet-600 to-violet-400 rounded-full transition-all duration-700"
                    style={{ width: totalCount > 0 ? `${(matchCount / totalCount) * 100}%` : '0%' }}
                  />
                </div>
                <div className="text-center">
                  <div className={`text-2xl font-bold font-mono ${
                    avgConf >= 0.6 ? 'text-emerald-400' : avgConf >= 0.3 ? 'text-amber-400' : 'text-zinc-400'
                  }`}>
                    {Math.round(avgConf * 100)}%
                  </div>
                  <div className="text-[10px] text-zinc-500 uppercase tracking-wider">Avg Score</div>
                </div>
              </div>

              {results.map((result, idx) => {
                const isMatch = result.is_match
                const originalImage = selectedImages.find(f => f.name === result.filename)

                if (result.error) {
                  return (
                    <div key={idx} className="p-4 rounded-xl bg-red-950/30 border border-red-900/50 text-red-400 text-sm flex items-start gap-2">
                      <span className="font-mono text-zinc-400">{result.filename}:</span> {result.error}
                    </div>
                  )
                }

                return (
                  <div key={idx} className={`rounded-xl border p-5 animate-fade-in
                    ${isMatch
                      ? 'bg-emerald-950/10 border-emerald-800/30'
                      : 'bg-red-950/10 border-red-800/30'}`}>

                    {/* Filename row */}
                    <div className="flex items-center gap-2 mb-5 pb-3 border-b border-zinc-800/50">
                      <span className="text-[11px] font-mono text-zinc-400 bg-zinc-900 px-2.5 py-1 rounded-md truncate flex-1 border border-zinc-800">
                        {result.filename}
                      </span>
                    </div>

                    {/* Score + Verdict */}
                    <div className="flex items-center gap-6 mb-5">
                      <ScoreRing confidence={result.confidence || 0} />
                      <div className="flex-1 space-y-3">
                        <VerdictBadge isMatch={isMatch} confidence={result.confidence} />

                        {/* Reference logo thumbnail */}
                        {(result.reference_logo_url || referencePreviewUrl) && (
                          <div className="flex items-center gap-2">
                            <span className="text-[10px] text-zinc-600">Reference:</span>
                            <div className="w-8 h-8 rounded overflow-hidden border border-zinc-700 bg-black/40 flex items-center justify-center p-0.5">
                              <img
                                src={referencePreviewUrl || result.reference_logo_url}
                                alt={`${brand} reference`}
                                className="w-full h-full object-contain"
                                onError={(e) => { e.target.style.display = 'none' }}
                              />
                            </div>
                            {isMatch && (
                              <span className="text-[10px] text-zinc-500">
                                via {[
                                  result.match_details?.is_sift_match     && 'SIFT',
                                  result.match_details?.is_template_match && 'Template',
                                  result.match_details?.is_shape_match    && 'Shape',
                                  result.match_details?.text_detected     && 'OCR',
                                  result.match_details?.is_phash_match    && 'pHash',
                                  result.match_details?.is_orb_match      && 'ORB',
                                ].filter(Boolean).join(', ') || 'OpenCV'}
                              </span>
                            )}
                          </div>
                        )}
                      </div>
                    </div>

                    {/* CV Metrics grid */}
                    {result.match_details && (
                      <div className="mb-5">
                        <div className="text-[10px] text-zinc-600 uppercase tracking-widest mb-2 font-semibold">CV Algorithm Breakdown</div>
                        <MetricGrid details={result.match_details} />
                      </div>
                    )}

                    {/* ── Visualization tabs ─────────────────────────────── */}
                    {(result.visualization || result.canny_visualization) && (
                      <div className="space-y-2 mt-2">
                        <div className="flex items-center gap-2">
                          <span className="text-[10px] text-zinc-600 uppercase tracking-widest font-semibold">Visualization</span>
                          <div className="flex items-center gap-1 ml-1">
                            {result.visualization && (
                              <button
                                onClick={() => setActiveViz('sift')}
                                className={`px-2.5 py-0.5 rounded text-[9px] font-semibold tracking-wider uppercase transition-colors
                                  ${activeViz === 'sift'
                                    ? 'bg-blue-500/20 text-blue-400 border border-blue-500/40'
                                    : 'text-zinc-500 border border-transparent hover:border-zinc-800'}`}
                              >
                                SIFT
                              </button>
                            )}
                            {result.canny_visualization && (
                              <button
                                onClick={() => setActiveViz('canny')}
                                className={`px-2.5 py-0.5 rounded text-[9px] font-semibold tracking-wider uppercase transition-colors
                                  ${activeViz === 'canny'
                                    ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40'
                                    : 'text-zinc-500 border border-transparent hover:border-zinc-800'}`}
                              >
                                Canny
                              </button>
                            )}
                          </div>
                        </div>

                        <div
                          className="relative rounded-lg overflow-hidden border border-zinc-700 bg-black/40 group cursor-zoom-in"
                          onClick={() => {
                            setVisualizerImage(activeViz === 'sift' ? result.visualization : result.canny_visualization)
                            setVisualizerOpen(true)
                          }}
                        >
                          <img
                            src={activeViz === 'sift' ? result.visualization : result.canny_visualization}
                            alt={activeViz === 'sift' ? 'SIFT Visualization' : 'Canny Edge Comparison'}
                            className="w-full object-contain transition-transform duration-500 group-hover:scale-[1.01]"
                          />
                          <div className="absolute top-2 right-2 bg-black/60 text-zinc-400 text-[9px] px-2 py-0.5 rounded backdrop-blur">
                            Click to zoom
                          </div>
                        </div>

                        {activeViz === 'sift' && result.sift_stats && (
                          <div className="flex justify-between text-[9px] font-mono text-zinc-500 bg-zinc-900/80 p-2 rounded border border-zinc-800">
                            <span title="Reference Keypoints">REF: <span className="text-zinc-300">{result.sift_stats.kp_reference}</span></span>
                            <span title="Query Keypoints">QRY: <span className="text-zinc-300">{result.sift_stats.kp_query}</span></span>
                            <span title="Good Matches">Good: <span className="text-zinc-300">{result.sift_stats.lowe_matches}</span></span>
                            <span title="RANSAC Inliers">Inliers: <span className={result.sift_stats.ransac_inliers >= 8 ? 'text-emerald-400 font-bold' : 'text-red-400'}>{result.sift_stats.ransac_inliers}</span></span>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>

      <VisualizerModal
        isOpen={visualizerOpen}
        onClose={() => { setVisualizerOpen(false); setVisualizerImage(null) }}
        image={visualizerImage}
        brand={brand}
      />
    </div>
  )
}
