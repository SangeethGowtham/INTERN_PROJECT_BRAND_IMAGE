import { useState, useRef, useEffect } from 'react'
import { getSuggestions, isKnownBrand, loadBrandsFromBackend } from '../data/brands'

export default function SearchBar({ onSearch, loading }) {
  const [query, setQuery]               = useState('')
  const [suggestions, setSuggestions]   = useState([])
  const [showDropdown, setShowDropdown] = useState(false)
  const [inlineError, setInlineError]   = useState('')
  const [activeIdx, setActiveIdx]       = useState(-1)
  const [brandsLoaded, setBrandsLoaded] = useState(false)
  const wrapperRef = useRef(null)

  // Load full brand list from backend on mount
  useEffect(() => {
    loadBrandsFromBackend().then(() => setBrandsLoaded(true))
  }, [])

  // Close dropdown on outside click
  useEffect(() => {
    function handleClick(e) {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) {
        setShowDropdown(false)
      }
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [])

  const handleChange = (e) => {
    const val = e.target.value
    setQuery(val)
    setInlineError('')
    setActiveIdx(-1)

    if (val.length >= 2) {
      const matches = getSuggestions(val, 10)
      setSuggestions(matches)
      setShowDropdown(matches.length > 0)
    } else {
      setSuggestions([])
      setShowDropdown(false)
    }
  }

  const handleSelect = (item) => {
    const name = typeof item === 'string' ? item : item.name
    setQuery(name)
    setShowDropdown(false)
    setInlineError('')
    onSearch(name)
  }

  const handleKeyDown = (e) => {
    if (!showDropdown) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActiveIdx((i) => Math.min(i + 1, suggestions.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActiveIdx((i) => Math.max(i - 1, -1))
    } else if (e.key === 'Enter' && activeIdx >= 0) {
      e.preventDefault()
      handleSelect(suggestions[activeIdx])
    } else if (e.key === 'Escape') {
      setShowDropdown(false)
    }
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    const q = query.trim()
    if (!q) return

    if (!isKnownBrand(q)) {
      setInlineError(`"${q}" not in dataset — searching via API anyway…`)
      setShowDropdown(false)
      onSearch(q)
      return
    }

    setInlineError('')
    setShowDropdown(false)
    onSearch(q)
  }

  const sourceLabel = (source) => {
    if (source === 'dataset') return { text: 'Dataset', bg: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/25' }
    return                          { text: 'API',     bg: 'bg-blue-500/15 text-blue-400 border-blue-500/25' }
  }

  const categoryLabel = (category) => {
    if (!category) return null
    const colors = {
      Food:           'text-amber-400',
      Leisure:        'text-pink-400',
      Medical:        'text-cyan-400',
      Necessities:    'text-lime-400',
      Others:         'text-zinc-400',
      Sports:         'text-orange-400',
      Transportation: 'text-blue-400',
    }
    return <span className={`text-[9px] ml-auto font-medium ${colors[category] || 'text-zinc-500'}`}>{category}</span>
  }

  return (
    <div ref={wrapperRef} className="w-full max-w-2xl mx-auto">
      <form onSubmit={handleSubmit} className="relative">
        <div className="relative flex items-center group">
          {/* Search icon */}
          <div className="absolute left-5 text-zinc-500 pointer-events-none group-focus-within:text-zinc-300 transition-colors">
            <svg width="22" height="22" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <circle cx="11" cy="11" r="8" />
              <path d="m21 21-4.35-4.35" strokeLinecap="round" />
            </svg>
          </div>

          <input
            id="brand-search-input"
            type="text"
            value={query}
            onChange={handleChange}
            onKeyDown={handleKeyDown}
            onFocus={() => query.length >= 2 && suggestions.length > 0 && setShowDropdown(true)}
            placeholder="Search any brand — Nike, BMW, Starbucks, Coca-Cola…"
            autoComplete="off"
            spellCheck="false"
            className={`
              flex-1 rounded-xl border bg-zinc-900/50 py-4 pl-14 pr-32
              text-lg text-zinc-100 placeholder-zinc-600 font-medium
              outline-none shadow-sm transition-all duration-300
              ${inlineError
                ? 'border-amber-700/60 focus:border-amber-500'
                : 'border-zinc-800 focus:border-zinc-500 focus:bg-zinc-900 focus:shadow-[0_0_0_1px_rgba(161,161,170,0.2)] hover:border-zinc-700'
              }
            `}
          />

          <div className="absolute right-2 flex items-center">
            <button
              id="brand-search-button"
              type="submit"
              disabled={loading || !query.trim()}
              className="btn-primary whitespace-nowrap !py-2 !px-4 text-sm"
            >
              {loading ? (
                <>
                  <svg className="animate-spin -ml-1 mr-2 h-4 w-4" viewBox="0 0 24 24" fill="none">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                  </svg>
                  Detecting
                </>
              ) : (
                <>
                  Detect
                  <svg width="14" height="14" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5} className="ml-1.5 opacity-70">
                    <path d="M5 12h14M12 5l7 7-7 7" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </>
              )}
            </button>
          </div>
        </div>

        {/* ── Autocomplete Dropdown ─────────────────────────────────────────── */}
        {showDropdown && suggestions.length > 0 && (() => {
          const datasetItems = suggestions.filter(s => s.source === 'dataset')
          const apiItems     = suggestions.filter(s => s.source === 'api')
          let globalIdx = -1

          const renderItem = (item) => {
            globalIdx++
            const idx = globalIdx
            const lbl = sourceLabel(item.source)
            return (
              <button
                key={item.name}
                type="button"
                onMouseDown={() => handleSelect(item)}
                className={`
                  w-full text-left px-5 py-2.5 text-sm transition-colors
                  flex items-center gap-3
                  ${idx === activeIdx
                    ? 'bg-zinc-700/60 text-white'
                    : 'text-zinc-300 hover:bg-zinc-800/80 hover:text-white'
                  }
                `}
              >
                <span className={`shrink-0 text-[10px] font-bold px-1.5 py-0.5 rounded border tracking-wide ${lbl.bg}`}>
                  {lbl.text}
                </span>
                <span className="flex-1">{item.name}</span>
                {categoryLabel(item.category)}
              </button>
            )
          }

          return (
            <div className="absolute top-full left-0 right-0 mt-1.5 bg-zinc-900 border border-zinc-700/80 rounded-xl z-50 overflow-hidden shadow-2xl max-h-80 overflow-y-auto">
              {datasetItems.length > 0 && (
                <>
                  <div className="px-4 py-1.5 text-[10px] font-semibold uppercase tracking-widest text-zinc-500 border-b border-zinc-800 bg-zinc-950/60">
                    📁 LogoDet-3K Dataset — local logos available
                  </div>
                  {datasetItems.map(renderItem)}
                </>
              )}
              {apiItems.length > 0 && (
                <>
                  <div className="px-4 py-1.5 text-[10px] font-semibold uppercase tracking-widest text-zinc-500 border-b border-zinc-800 bg-zinc-950/60 mt-0.5">
                    🌐 API — fetched from web
                  </div>
                  {apiItems.map(renderItem)}
                </>
              )}
            </div>
          )
        })()}
      </form>

      {/* ── Inline Warning (soft — search still proceeds) ────────────────── */}
      {inlineError && (
        <div className="mt-3 flex items-start gap-2 px-1">
          <svg width="15" height="15" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} className="shrink-0 mt-0.5 text-amber-400">
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v4m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
          </svg>
          <p className="text-amber-400 text-sm">{inlineError}</p>
        </div>
      )}
    </div>
  )
}
