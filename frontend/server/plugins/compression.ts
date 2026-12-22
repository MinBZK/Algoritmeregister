import { promisify } from 'node:util'
import { brotliCompress, constants, gzip } from 'node:zlib'

/**
 * Compresses dynamic (server-rendered) responses. `nitro.compressPublicAssets`
 * only covers files under public/ and _nuxt/ at build time, so SSR HTML went
 * out uncompressed.
 *
 * Safe to run underneath a proxy that compresses as well: a response that
 * already carries Content-Encoding is passed through untouched.
 */

const gzipAsync = promisify(gzip)
const brotliAsync = promisify(brotliCompress)

// Below roughly one MTU the header overhead and CPU are not worth it, and very
// small payloads can even grow.
const MIN_SIZE = 1024

// Only content that actually benefits. Everything else (images, fonts, woff2,
// PDFs, video) is already compressed and would just burn CPU for nothing.
const COMPRESSIBLE =
  /^(?:text\/|application\/(?:json|ld\+json|xml|javascript|manifest\+json)|image\/svg\+xml)/

// Brotli quality 4, not the default 11: 11 is meant for build-time
// pre-compression and is orders of magnitude slower per response.
const BROTLI_QUALITY = 4
const GZIP_LEVEL = 6

function negotiate(acceptEncoding: string): 'br' | 'gzip' | null {
  // No q-value parsing: q=0 clients are vanishingly rare and the only cost of
  // getting it wrong is a suboptimal encoding choice.
  if (/\bbr\b/.test(acceptEncoding)) return 'br'
  if (/\bgzip\b/.test(acceptEncoding)) return 'gzip'
  return null
}

export default defineNitroPlugin((nitroApp) => {
  nitroApp.hooks.hook('beforeResponse', async (event, response) => {
    const body = response?.body

    // Only buffered bodies. Streams are left alone: compressing them here
    // would mean buffering the whole thing in memory first.
    if (typeof body !== 'string' && !Buffer.isBuffer(body)) return

    if (event.path.split('?')[0]!.endsWith('/__nuxt_error')) return

    const headers = event.node.res.getHeaders()

    // Already encoded, by a route handler or a proxy in front of us.
    if (headers['content-encoding']) return

    const contentType = String(headers['content-type'] ?? '')
    if (!COMPRESSIBLE.test(contentType)) return

    const raw = Buffer.isBuffer(body) ? body : Buffer.from(body, 'utf8')
    if (raw.byteLength < MIN_SIZE) return

    const encoding = negotiate(
      String(event.node.req.headers['accept-encoding'] ?? '')
    )
    if (!encoding) {
      // Still advertise that the representation varies, so a shared cache does
      // not hand this uncompressed copy to a client that could take brotli.
      event.node.res.setHeader('Vary', 'Accept-Encoding')
      return
    }

    let compressed: Buffer
    try {
      compressed =
        encoding === 'br'
          ? await brotliAsync(raw, {
              params: {
                [constants.BROTLI_PARAM_QUALITY]: BROTLI_QUALITY,
                [constants.BROTLI_PARAM_SIZE_HINT]: raw.byteLength,
              },
            })
          : await gzipAsync(raw, { level: GZIP_LEVEL })
    } catch {
      // Never fail a page over compression -- send it uncompressed.
      return
    }

    // Pathological inputs can compress larger than the original.
    if (compressed.byteLength >= raw.byteLength) return

    response.body = compressed
    event.node.res.setHeader('Content-Encoding', encoding)
    event.node.res.setHeader('Content-Length', compressed.byteLength)
    event.node.res.setHeader('Vary', 'Accept-Encoding')
  })
})
