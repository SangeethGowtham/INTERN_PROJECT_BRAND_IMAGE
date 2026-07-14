/**
 * Backwards-compatibility shim.
 * All code now uses src/data/brands.js.
 * This file just re-exports everything from there.
 */
export {
  DATASET_BRANDS,
  API_BRANDS,
  ALL_BRANDS,
  loadBrandsFromBackend,
  isKnownBrand,
  isKnownBrand as isFortune500,
  getSuggestions,
} from './brands'
