// Shrink the boundary files in public/geojson/ that BaseMapSvg.vue fetches.
//
// The PDOK/CBS exports carry 16 decimal places and far more vertices than the
// maps can show: every map renders through `geoIdentity().fitSize([1200, 420])`,
// so one pixel is ~0.0067 degrees. This applies Douglas-Peucker at a tolerance
// below one rendered pixel, rounds to matching precision, and drops the
// properties no component reads. Run after refreshing the source data:
//
//   node scripts/simplify-geojson.mjs           # rewrite in place
//   node scripts/simplify-geojson.mjs --check   # report only, touch nothing
import { readFileSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

// The only properties BaseMapSvg.vue reads: statnaam/waterschap/od_naam for
// labels, statcode/od_code to join against the ROO counts. `tooltips` is
// attached at runtime, not stored.
const KEEP_PROPERTIES = new Set([
  'statcode',
  'statnaam',
  'waterschap',
  'od_naam',
  'od_code',
])

// tolerance is in each file's own coordinate units, decimals matches it.
// The lat/lon files: 0.0008 deg is ~0.12 px at the render scale above.
// omgevingsdienstgrenzen.json is in RD (EPSG:28992) metres instead, where the
// same fraction of a pixel works out to ~60 m.
const FILES = {
  'gemeentegrenzen.json': { tolerance: 0.0008, decimals: 5 },
  'waterschapsgrenzen.json': { tolerance: 0.0008, decimals: 5 },
  'provinciegrenzen.json': { tolerance: 0.0008, decimals: 5 },
  'GGD-regios.json': { tolerance: 0.0008, decimals: 5 },
  'veiligheidsregiosgrenzen.json': { tolerance: 0.0008, decimals: 5 },
  'omgevingsdienstgrenzen.json': { tolerance: 60, decimals: 1 },
}

// How deep the coordinate nesting goes before reaching a ring of points.
const RING_DEPTH = {
  LineString: 0,
  MultiLineString: 1,
  Polygon: 1,
  MultiPolygon: 2,
}

function perpendicularDistance([px, py], [ax, ay], [bx, by]) {
  const dx = bx - ax
  const dy = by - ay
  if (dx === 0 && dy === 0) return Math.hypot(px - ax, py - ay)
  const t = Math.min(
    1,
    Math.max(0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy))
  )
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy))
}

// Iterative Douglas-Peucker; recursion blows the stack on the largest rings.
function douglasPeucker(points, tolerance) {
  if (points.length < 3) return points
  const keep = new Array(points.length).fill(false)
  keep[0] = true
  keep[points.length - 1] = true
  const stack = [[0, points.length - 1]]
  while (stack.length > 0) {
    const [from, to] = stack.pop()
    if (to - from < 2) continue
    let furthest = -1
    let maxDistance = -1
    for (let i = from + 1; i < to; i++) {
      const distance = perpendicularDistance(
        points[i],
        points[from],
        points[to]
      )
      if (distance > maxDistance) {
        maxDistance = distance
        furthest = i
      }
    }
    if (maxDistance > tolerance) {
      keep[furthest] = true
      stack.push([from, furthest], [furthest, to])
    }
  }
  return points.filter((_, i) => keep[i])
}

function simplifyRing(ring, { tolerance, decimals }) {
  const isClosed =
    ring.length > 1 &&
    ring[0][0] === ring[ring.length - 1][0] &&
    ring[0][1] === ring[ring.length - 1][1]
  const open = isClosed ? ring.slice(0, -1) : ring

  const factor = 10 ** decimals
  const round = (v) => Math.round(v * factor) / factor
  const simplified = douglasPeucker(open, tolerance).map(([x, y]) => [
    round(x),
    round(y),
  ])

  // Rounding can collapse neighbours onto each other.
  const deduped = simplified.slice(0, 1)
  for (const point of simplified.slice(1)) {
    const previous = deduped[deduped.length - 1]
    if (point[0] !== previous[0] || point[1] !== previous[1])
      deduped.push(point)
  }

  if (!isClosed) return deduped.length > 1 ? deduped : null
  // A ring needs three distinct vertices to still enclose an area.
  if (deduped.length < 3) return null
  return [...deduped, deduped[0]]
}

function simplifyCoordinates(coordinates, depth, options) {
  if (depth === 0) return simplifyRing(coordinates, options)
  const parts = []
  for (const part of coordinates) {
    const simplified = simplifyCoordinates(part, depth - 1, options)
    if (simplified) parts.push(simplified)
  }
  return parts.length > 0 ? parts : null
}

function simplifyFeature(feature, options) {
  const depth = RING_DEPTH[feature.geometry?.type]
  if (depth === undefined) return feature
  const coordinates = simplifyCoordinates(
    feature.geometry.coordinates,
    depth,
    options
  )
  if (!coordinates) return null
  return {
    type: 'Feature',
    properties: Object.fromEntries(
      Object.entries(feature.properties ?? {}).filter(([key]) =>
        KEEP_PROPERTIES.has(key)
      )
    ),
    geometry: { type: feature.geometry.type, coordinates },
  }
}

function countVertices(collection) {
  let total = 0
  const walk = (node) => {
    if (typeof node[0] === 'number') total++
    else for (const child of node) walk(child)
  }
  for (const feature of collection.features) walk(feature.geometry.coordinates)
  return total
}

const check = process.argv.includes('--check')
const geojsonDir = fileURLToPath(new URL('../public/geojson/', import.meta.url))
const mb = (bytes) => (bytes / 1e6).toFixed(2)

let before = 0
let after = 0
for (const [name, options] of Object.entries(FILES)) {
  const path = `${geojsonDir}${name}`
  const original = readFileSync(path, 'utf8')
  const collection = JSON.parse(original)

  const features = collection.features
    .map((feature) => simplifyFeature(feature, options))
    .filter(Boolean)
  if (features.length !== collection.features.length) {
    console.error(
      `${name}: ${collection.features.length - features.length} feature(s) collapsed away at tolerance ${options.tolerance}`
    )
    process.exit(1)
  }
  const simplified = { type: 'FeatureCollection', features }
  const output = JSON.stringify(simplified)

  before += original.length
  after += output.length
  console.log(
    `${name.padEnd(30)} ${mb(original.length)} MB -> ${mb(output.length)} MB` +
      `  (${countVertices(collection).toLocaleString('en')} -> ${countVertices(simplified).toLocaleString('en')} vertices)`
  )
  if (!check) writeFileSync(path, output)
}

console.log(
  `\ntotal ${mb(before)} MB -> ${mb(after)} MB ` +
    `(${(100 * (1 - after / before)).toFixed(1)}% smaller)${check ? ' [--check: nothing written]' : ''}`
)
