import axios from 'axios'

// Dynamic sitemap URLs (published algorithms + Algoritmekader pages), registered
// via `sitemap.sources` in nuxt.config.ts. Caching is handled by @nuxtjs/sitemap.
export default defineSitemapEventHandler(async () => {
  try {
    const response = await axios.get(
      process.env.NUXT_PUBLIC_API_BASE_URL + '/sitemap-urls'
    )
    return response.data
  } catch (error) {
    // Drop only the dynamic URLs; the static part of the sitemap still renders.
    console.error('Failed to fetch dynamic sitemap URLs', error)
    return []
  }
})
