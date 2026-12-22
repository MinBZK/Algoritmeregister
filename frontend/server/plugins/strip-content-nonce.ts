const TAG = /<[a-zA-Z][^<>]*>?/g
const NONCE_ATTR = /\snonce="[^"]*"/g

export function stripContentNonce(html: string): string {
  return html.replace(TAG, (tag) => tag.replace(NONCE_ATTR, ''))
}

export default defineNitroPlugin((nitroApp) => {
  // Registered late on purpose: nuxt-security stamps its nonces in a render:html hook added after this plugin.
  nitroApp.hooks.hookOnce('request', () => {
    nitroApp.hooks.hook('render:html', (html) => {
      html.body = html.body.map(stripContentNonce)
    })
  })
})
