export type AkTocNode = {
  id: string
  text: string
  children: AkTocNode[]
}

const HEADING_RE = /<h([23])\b([^>]*)>([\s\S]*?)<\/h\1>/g
const ID_ATTR_RE = /\bid="([^"]*)"/
const TAG_RE = /<[^>]+>/g

// Pure string extraction (no DOMParser) so this works identically during
// Nuxt SSR and after hydration -- render_ak_markdown() already bakes an
// `id` onto every <h2>/<h3> via the `toc` extension (brok 2.1), this just
// reads it back out of body_html. `id` is NOT guaranteed to be the first
// attribute: a heading with an attr_list annotation (e.g.
// `## Kop { data-search-exclude }`, real in levenscyclus/ontwerp.md)
// renders as `<h2 data-search-exclude="..." id="...">` -- verified against
// render_ak_markdown() directly, not assumed -- so `id` is extracted from
// the whole attribute string, not read off a fixed position.
export const extractAkToc = (html: string): AkTocNode[] => {
  const roots: AkTocNode[] = []
  let currentH2: AkTocNode | null = null

  for (const match of html.matchAll(HEADING_RE)) {
    const [, level, attrs, inner] = match
    if (level === undefined || attrs === undefined || inner === undefined) {
      continue
    }
    const idMatch = ID_ATTR_RE.exec(attrs)
    if (!idMatch || idMatch[1] === undefined) {
      continue
    }
    const node: AkTocNode = {
      id: idMatch[1],
      text: inner.replace(TAG_RE, '').trim(),
      children: [],
    }
    if (level === '2') {
      roots.push(node)
      currentH2 = node
    } else if (currentH2) {
      currentH2.children.push(node)
    } else {
      // An <h3> before any <h2> in this body -- shouldn't happen given the
      // source's own heading discipline, but don't silently drop it.
      roots.push(node)
    }
  }

  return roots
}
