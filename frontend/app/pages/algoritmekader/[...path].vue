<template>
  <div class="container row ak-page-body">
    <div class="ak-page-body__main">
      <div
        v-if="page?.is_preview"
        class="alert alert--warning ak-preview-banner"
        role="status"
      >
        <div class="alert__inner">
          <strong>{{ t('akPreview.title') }}</strong>
          <p>{{ t('akPreview.text') }}</p>
          <p v-if="!inNavigation">
            {{ t('akPreview.unpublishedNavigation') }}
          </p>
        </div>
      </div>
      <h1>{{ page?.title }}</h1>
      <div v-if="page" v-ak-glossary-terms class="ak-body">
        <template v-for="(segment, i) in bodySegments" :key="i">
          <div
            v-if="segment.type === 'html'"
            v-internal-links
            v-html="segment.html"
          ></div>
          <details
            v-else-if="segment.type === 'expander'"
            :class="segment.className"
            :open="segment.open"
          >
            <summary v-html="segment.summary"></summary>
            <template v-for="(child, j) in segment.children" :key="j">
              <div
                v-if="child.type === 'html'"
                v-internal-links
                v-html="child.html"
              ></div>
              <AkBodyBlock
                v-else
                :segment="child"
                :page-id="page.id"
                :tags="page.tags"
                :allow-export="page.allow_excel_export"
              />
            </template>
          </details>
          <AkBodyBlock
            v-else
            :segment="segment"
            :page-id="page.id"
            :tags="page.tags"
            :allow-export="page.allow_excel_export"
          />
        </template>
      </div>
      <AkChildCards :children="childPages" />
    </div>
    <aside v-if="showToc" class="ak-toc" aria-label="Inhoudsopgave">
      <h2 class="ak-toc__heading">Inhoudsopgave</h2>
      <AkToc :items="tocItems" />
    </aside>
  </div>
</template>

<script setup lang="ts">
import algoritmekaderService from '@/services/algoritmekader'
import { useAkNavigation } from '@/composables/useAkNavigation'
import { extractAkToc } from '@/composables/useAkToc'
import { splitAkBodySegments } from '@/composables/useAkBodySegments'
import { addMissingTableCaptions } from '@/composables/useAkTableCaptions'
import AkChildCards from '@/components/algoritmekader/AkChildCards.vue'
import AkToc from '@/components/algoritmekader/AkToc.vue'
import AkBodyBlock from '@/components/algoritmekader/AkBodyBlock.vue'
import { providePageTitle } from '~~/utils'

// Brok 2.1: body_html is the render pipeline's output (markdown +
// pymdown-extensions, backend-side) -- same v-html + v-internal-links
// pattern as organisatie's about/contact_info fields.

definePageMeta({ layout: 'algoritmekader' })

const { t } = useI18n()
const route = useRoute()
const segments = (route.params.path as string[]) || []
const isRoot = segments.length === 0
// ak_page.path van de Home-pagina is "/index", geen "/" -- geverifieerd in de
// database, niet aangenomen.
const akPath = isRoot ? '/index' : `/${segments.join('/')}`

// CMS "Voorbeeld op website" token -- see getPage(). An invalid or expired
// token is a 404 from the API, never a silent fallback to the live page.
const voorbeeld =
  typeof route.query.voorbeeld === 'string' ? route.query.voorbeeld : undefined

const { data: page } = await algoritmekaderService.getPage(akPath, voorbeeld)

if (!page.value) {
  throw createError({ statusCode: 404, fatal: true })
}

// The API also answers on a page's *old* paths (ak_page_redirect: the 249
// migrated MkDocs URLs, plus one per path the CMS changes when an editor moves
// or renames a page -- brok 4.5). It returns the page's current `path`, so a
// mismatch means we were reached through an old URL.
//
// Send the visitor on with a real 301 instead of serving the content here:
// answering on both URLs would be duplicate content, and the canonical below
// would disagree with the address bar. `useLocalePath` keeps the language
// prefix; '/index' is the Home page, whose public URL has no path segment.
if (!voorbeeld && page.value.path !== akPath) {
  const localePath = useLocalePath()
  const target = page.value.path === '/index' ? '' : page.value.path
  // De query gaat mee: een bronlink van de assistent draagt de passage erin.
  await navigateTo(
    { path: localePath(`/algoritmekader${target}`), query: route.query },
    { redirectCode: 301 }
  )
}

// Brok 3.7: canonical URL from the site's own configured base -- the same
// base @nuxtjs/sitemap uses (frontend/nuxt.config.ts's `site.url`) -- so a
// page's canonical link always matches its sitemap.xml entry.
const canonicalUrl = computed(
  () =>
    `${useSiteConfig().url}/nl/algoritmekader${akPath === '/index' ? '' : akPath}`
)

useHead({
  title: page.value.title,
  link: [{ rel: 'canonical', href: canonicalUrl.value }],
})
useSeoMeta({
  description: page.value.meta_description,
  ogDescription: page.value.meta_description,
})
if (voorbeeld) {
  // Keep an unpublished snapshot out of search engines, and keep the token
  // out of the Referer header of any link the editor clicks from here.
  useSeoMeta({ robots: 'noindex, nofollow', referrer: 'no-referrer' })
}
providePageTitle({ title: page.value.title, labelType: 'plain-text' })

// Gedeeld met de layout (zijbalk) en AppBreadcrumb.vue -- één keer laden,
// niet per pagina opnieuw (zie useAkNavigation.ts).
const { navigation, ensureLoaded } = useAkNavigation()
await ensureLoaded()

// A never-published page is not in the navigation tree (published pages only),
// so the preview banner says why the sidebar does not show it.
const inNavigation = computed(() =>
  navigation.value.some((node) => node.id === page.value?.id)
)

// Grid-cards companion (brok 2.1): the child pages the ETL's grid-cards
// extraction pulled out of body -- rendered from the tree instead.
const childPages = computed(() =>
  navigation.value.filter(
    (node) => node.parent_id === page.value?.id && node.in_navigation
  )
)

// Brok 3.4: body_html contains placeholder <div>s where the ETL importer
// resolved a list_*/tags* macro (badge/filterable-table content the
// original MkDocs site generates, see the internal design notes,
// "3.4 — ... (MVP)"). Vue cannot mount a live component inside v-html
// content, so the body is split into segments here and rendered as a
// v-for instead of one v-html block -- the interactive table/badge
// components need to appear *in the middle of* the surrounding prose.
const bodySegments = computed(() =>
  splitAkBodySegments(page.value?.body_html ?? '').map((segment) => {
    if (segment.type === 'html') {
      return { ...segment, html: addMissingTableCaptions(segment.html) }
    }
    if (segment.type === 'expander') {
      return {
        ...segment,
        children: segment.children.map((child) =>
          child.type === 'html'
            ? { ...child, html: addMissingTableCaptions(child.html) }
            : child
        ),
      }
    }
    return segment
  })
)

// Brok 3.2c: TOC derived from body_html's own <h2>/<h3> id-anchors (already
// baked in since brok 2.1) -- pure string extraction, so it works
// identically during SSR and after hydration. Hidden when the source set
// `hide: [toc]` (hide_toc) or when there are simply no headings to list.
const tocItems = computed(() => extractAkToc(page.value?.body_html ?? ''))
const showToc = computed(
  () => !page.value?.hide_toc && tocItems.value.length > 0
)
</script>

<style scoped>
/* .container--centered (49em) would leave no room for a second column, so
   this page manages its own, narrower max-width on .ak-page-body__main
   instead -- the article text keeps the same reading width as before,
   the TOC gets the rest of .container's 74em. */
.ak-page-body {
  display: flex;
  align-items: flex-start;
  gap: 2em;
}

.ak-page-body__main {
  flex: 1 1 auto;
  min-width: 0;
  max-width: 49em;
}

.ak-preview-banner {
  margin-bottom: 1em;
}

.ak-toc {
  flex: 0 0 16em;
  position: sticky;
  top: 1em;
}

.ak-toc__heading {
  font-weight: 700;
  margin: 0 0 0.5em;
}

/* Same breakpoint as .ak-sidebar (frontend/app/layouts/algoritmekader.vue):
   the design's TOC only exists in the desktop 3-column layout. */
@media only screen and (max-width: 64.99em) {
  .ak-toc {
    display: none;
  }
}
</style>
