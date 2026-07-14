/**
 * brands.js — Brand registry for the Brand Recognition System.
 *
 * Primary source: dynamically fetched from the backend /brands endpoint,
 * which scans the LogoDet-3K dataset folders at startup.
 *
 * Fallback: static list of well-known brands from all 7 LogoDet-3K categories.
 */

// ── Static fallback — key brands from each LogoDet-3K category ───────────────

export const DATASET_BRANDS = [
  // Food
  "McDonald's", "Starbucks", "Coca-Cola", "Heineken", "Nestle",
  "General Mills", "Heinz", "Pepsi", "Chipotle Mexican Grill",
  "IHOP", "Applebee's", "Hardee's", "Boston Market", "Cinnabon",
  "Corona", "Budweiser", "Guinness", "Costa Coffee", "Subway",
  "Burger King", "KFC", "Pizza Hut", "Domino's",

  // Leisure
  "Netflix", "Spotify", "Disney", "Warner Bros", "Universal",
  "Sony Pictures", "Nintendo", "PlayStation", "Xbox",

  // Medical
  "Johnson & Johnson", "Pfizer", "Abbott", "Medtronic", "Novartis",

  // Necessities
  "Procter & Gamble", "Colgate", "Unilever", "Henkel", "3M",

  // Others
  "Costco", "General Electric", "Marriott International", "Carrefour",

  // Sports
  "Nike", "Adidas", "Puma", "Reebok", "Under Armour",
  "Asics", "Wilson", "Callaway", "New Balance",

  // Transportation
  "BMW", "Toyota", "Chevrolet", "ExxonMobil", "Chevron",
  "Hyundai", "Mazda", "Bridgestone", "Continental",
  "Lamborghini", "Maserati", "Bentley", "Citroen",
  "Ford", "Mercedes-Benz", "Volkswagen", "Audi", "Honda",

  // Electronics (Necessities / Others)
  "Apple", "IBM", "Intel", "Canon", "ASUS", "Sony", "Logitech",
  "Epson", "Panasonic", "Philips", "BlackBerry", "HTC", "Ericsson",
  "Gigabyte", "BenQ", "Samsung", "LG",

  // Fashion
  "Guess", "Calvin Klein", "Tommy Hilfiger",
  "Hugo Boss", "Armani", "Prada", "Versace", "Columbia",
  "Converse", "Hanes", "Ralph Lauren", "Timberland",
  "Zara", "Abercrombie & Fitch", "American Eagle", "Burberry",
]

// ── API brands (web-only, no local dataset folder) ────────────────────────────
export const API_BRANDS = [
  "Walmart", "Amazon", "Microsoft", "Alphabet", "AT&T",
  "Meta Platforms", "Tesla", "Uber Technologies",
  "Airbnb", "Twitter", "Snap", "PayPal Holdings",
  "Visa", "Mastercard", "JPMorgan Chase", "Goldman Sachs Group",
  "Bank of America", "Wells Fargo", "Citigroup",
  "SAP", "Adobe Systems", "Siemens",
  "Target", "FedEx", "United Parcel Service", "Delta Air Lines",
  "American Airlines Group", "Southwest Airlines",
  "Boeing", "Lockheed Martin",
  "Merck", "AbbVie", "Eli Lilly",
  "Kimberly-Clark", "Kraft Heinz",
  "Home Depot", "Lowe's", "Best Buy",
  "Hilton", "Hyatt Hotels",
]

// ── Runtime store (populated from /brands on startup) ────────────────────────
let _runtimeBrands = null

/**
 * Load brands from the backend /brands endpoint.
 * Falls back to the static list on failure.
 * Returns array of { name, source, category } objects.
 */
export async function loadBrandsFromBackend() {
  if (_runtimeBrands !== null) return _runtimeBrands
  try {
    const res = await fetch('/brands', { signal: AbortSignal.timeout(3000) })
    if (res.ok) {
      const data = await res.json()
      if (Array.isArray(data.brands) && data.brands.length > 0) {
        _runtimeBrands = data.brands
        return _runtimeBrands
      }
    }
  } catch (_) {
    // fall through to static fallback
  }

  // Build static fallback
  const seen = new Set()
  const fallback = []
  for (const name of DATASET_BRANDS) {
    const k = name.toLowerCase().trim()
    if (!seen.has(k)) { seen.add(k); fallback.push({ name, source: 'dataset', category: '' }) }
  }
  for (const name of API_BRANDS) {
    const k = name.toLowerCase().trim()
    if (!seen.has(k)) { seen.add(k); fallback.push({ name, source: 'api', category: '' }) }
  }
  _runtimeBrands = fallback
  return _runtimeBrands
}

// Synchronous combined list (for SSR / first render)
export const ALL_BRANDS = [...new Set([...DATASET_BRANDS, ...API_BRANDS])]

/**
 * Check if a query matches any known brand (lenient: partial / word match OK).
 */
export function isKnownBrand(brand) {
  if (!brand) return false
  const q = brand.toLowerCase().trim()
  const list = _runtimeBrands || ALL_BRANDS.map(n => ({ name: n, source: 'api', category: '' }))
  return list.some(({ name }) => {
    const n = name.toLowerCase()
    return n === q || n.includes(q) || q.includes(n)
  })
}

// Keep legacy name for any old imports
export const isFortune500 = isKnownBrand

/**
 * Return autocomplete suggestions grouped: dataset first, then API.
 * Each item: { name, source: 'dataset' | 'api', category }
 */
export function getSuggestions(query, limit = 10) {
  if (!query || query.length < 2) return []
  const q = query.toLowerCase().trim()

  const list = _runtimeBrands || [
    ...DATASET_BRANDS.map(n => ({ name: n, source: 'dataset', category: '' })),
    ...API_BRANDS.map(n => ({ name: n, source: 'api', category: '' })),
  ]

  const datasetMatches = list.filter(b => b.source === 'dataset' && b.name.toLowerCase().includes(q))
  const apiMatches     = list.filter(b => b.source === 'api'     && b.name.toLowerCase().includes(q))

  // dataset first (local logos), then API
  return [...datasetMatches, ...apiMatches].slice(0, limit)
}

// Backwards-compat aliases for old imports from 'data/fortune500'
export { getSuggestions as getSuggestionsF500, isKnownBrand as isFortune500Check }
