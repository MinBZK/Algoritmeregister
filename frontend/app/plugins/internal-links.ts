// Links inside v-html content (CMS prose): internal anchors navigate via
// vue-router instead of a full page reload, and links that open a new tab say
// so to screen readers (WCAG 3.2.5).
// Apply with `v-internal-links` on the container element that holds v-html.

type HandlerEl = HTMLElement & {
  __internalLinksHandler?: (e: MouseEvent) => void
}

// `strategy: 'prefix'` (nuxt.config.ts) means every route except the bare
// root needs a locale prefix (/nl/...) or it 404s.
const LOCALE_PREFIX_RE = /^\/(nl|en|fy)(\/|$)/

export const NEW_TAB_NOTICE_CLASS = 'new-tab-notice'

export function announceNewTabs(el: HTMLElement, notice: string) {
  el.querySelectorAll<HTMLAnchorElement>('a[target="_blank"]').forEach(
    (anchor) => {
      if (anchor.querySelector(`.${NEW_TAB_NOTICE_CLASS}`)) return
      const span = document.createElement('span')
      span.className = `visually-hidden ${NEW_TAB_NOTICE_CLASS}`
      span.textContent = ` ${notice}`
      anchor.appendChild(span)
    }
  )
}

export default defineNuxtPlugin((nuxtApp) => {
  const router = nuxtApp.$router
  const localePath = useLocalePath()
  const notice = () => nuxtApp.$i18n.t('opensInNewTab')

  nuxtApp.vueApp.directive('internal-links', {
    mounted(el: HTMLElement) {
      announceNewTabs(el, notice())
      const handler = (e: MouseEvent) => {
        // Let modifier-key clicks open in new tab/window, etc.
        if (
          e.defaultPrevented ||
          e.button !== 0 ||
          e.metaKey ||
          e.ctrlKey ||
          e.shiftKey ||
          e.altKey
        )
          return

        const anchor = (e.target as HTMLElement | null)?.closest('a')
        if (!anchor) return

        if (anchor.target && anchor.target !== '_self') return
        if (anchor.hasAttribute('download')) return
        if (anchor.getAttribute('rel')?.split(/\s+/).includes('external'))
          return

        const href = anchor.getAttribute('href')
        if (!href) return
        if (
          href.startsWith('#') ||
          href.startsWith('mailto:') ||
          href.startsWith('tel:') ||
          href.startsWith('javascript:')
        )
          return

        let url: URL
        try {
          url = new URL(href, window.location.origin)
        } catch {
          return
        }
        if (url.origin !== window.location.origin) return
        if (url.pathname.startsWith('/api/')) return

        e.preventDefault()
        const path = url.pathname + url.search + url.hash
        // Backend-rendered content (e.g. Algoritmekader body_html) emits
        // locale-agnostic internal hrefs ("/algoritmekader/...") -- add the
        // current locale prefix unless the href already has one (other
        // v-html sources may already be locale-aware).
        router.push(
          LOCALE_PREFIX_RE.test(url.pathname) ? path : localePath(path)
        )
      }

      el.addEventListener('click', handler)
      ;(el as HandlerEl).__internalLinksHandler = handler
    },
    updated(el: HTMLElement) {
      announceNewTabs(el, notice())
    },
    beforeUnmount(el: HTMLElement) {
      const handler = (el as HandlerEl).__internalLinksHandler
      if (handler) {
        el.removeEventListener('click', handler)
        delete (el as HandlerEl).__internalLinksHandler
      }
    },
  })
})
