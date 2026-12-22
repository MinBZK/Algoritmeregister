const TAG = /<[a-zA-Z][^<>]*>?/g
const EMPTY_STYLE = /\sstyle=""(?=[\s/>])/g

export function stripEmptyStyle(html: string): string {
  return html.replace(TAG, (tag) => tag.replace(EMPTY_STYLE, ''))
}

export default defineNitroPlugin((nitroApp) => {
  nitroApp.hooks.hook('render:html', (html) => {
    html.body = html.body.map(stripEmptyStyle)
    html.bodyPrepend = html.bodyPrepend.map(stripEmptyStyle)
    html.bodyAppend = html.bodyAppend.map(stripEmptyStyle)
  })
})
