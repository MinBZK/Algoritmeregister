import type { GeoJson } from '@/services/aggregates'

// In-flight requests, shared by every map on the page. The dashboard mounts
// three maps backed by the same file and they render together, so the HTTP
// cache cannot collapse them -- none has answered yet. Handing later callers
// the first caller's promise makes it one request.
const requests = new Map<string, Promise<GeoJson>>()

/** Fetches a boundary file from `public/geojson/`, coalescing concurrent
 * callers for the same file into a single request. */
export const loadGeoJson = (file: string): Promise<GeoJson> => {
  const pending = requests.get(file)
  if (pending) return pending

  const request = $fetch<GeoJson>(`/geojson/${file}`).catch((error) => {
    // Never leave a rejected promise cached: a later map should be able to
    // retry rather than inherit the failure.
    requests.delete(file)
    throw error
  })
  requests.set(file, request)
  return request
}
