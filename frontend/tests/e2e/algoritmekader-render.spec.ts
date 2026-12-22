import { test, expect } from '@playwright/test'

// Brok 2.1: render pipeline (body_html) + grid-cards extraction companion.
// Requires the AK importer to have run against the local DB with the
// render pipeline wired in (249 pages, body_html populated).

test('body renders real HTML, not raw Markdown syntax', async ({ page }) => {
  await page.goto('/nl/algoritmekader/onderwerpen/data')

  // Real structure: headings and list items, not literal '##'/'*' text.
  await expect(page.locator('main h2, main h3').first()).toBeVisible()
  const listItems = page.locator('main ul li, main ol li')
  await expect(listItems.first()).toBeVisible()

  const bodyText = await page.locator('main').innerText()
  expect(bodyText).not.toContain('##')
  expect(bodyText.startsWith('#')).toBe(false)
})

test('an admonition renders as a styled block, not literal "!!! " text', async ({
  page,
}) => {
  // levenscyclus/ontwerp.md contains a real "!!! " admonition in its
  // source -- verified against the real file, not assumed.
  await page.goto('/nl/algoritmekader/levenscyclus/ontwerp')
  await expect(page.locator('main .admonition').first()).toBeVisible()

  const bodyText = await page.locator('main').innerText()
  expect(bodyText).not.toContain('!!!')
})

test('an internal cross-reference link navigates to the right AK page', async ({
  page,
}) => {
  await page.goto('/nl/algoritmekader/onderwerpen/data')
  const link = page.getByRole('link', { name: 'bias in je data' })

  // Retries the click itself (hydration race): the SSR markup already has
  // the correct locale-prefixed href by the time the page is visible, but
  // v-internal-links' click listener only attaches once Vue hydrates --
  // same pattern as the sidebar keyboard-toggle test above.
  await expect(async () => {
    await link.click()
    await expect(page).toHaveURL(
      /\/nl\/algoritmekader\/onderwerpen\/bias-en-non-discriminatie/
    )
  }).toPass({ timeout: 10_000 })

  await expect(page.locator('h1').first()).toContainText('Discriminerende')
})

test('an external link in the body is left untouched', async ({ page }) => {
  await page.goto('/nl/algoritmekader/onderwerpen/data')
  const link = page.getByRole('link', { name: 'Pseudonimiseren' })
  await expect(link).toHaveAttribute(
    'href',
    /^https:\/\/www\.autoriteitpersoonsgegevens\.nl/
  )
})

test('the body does not repeat the page title as a leading heading', async ({
  page,
}) => {
  // Almost every AK source file's body starts with a "# Titel" line that
  // duplicates its own frontmatter title -- stripped by the ETL
  // (strip_leading_heading). Only one <h1> should exist: the page's own,
  // from page.title.
  await page.goto('/nl/algoritmekader/soorten-algoritmes-en-ai/generatieve-ai')
  await expect(page.locator('h1')).toHaveCount(1)
  await expect(page.locator('h1')).toHaveText('Generatieve AI')
})

test('a grid-cards index page shows AkChildCards, not raw HTML markup', async ({
  page,
}) => {
  await page.goto('/nl/algoritmekader/onderwerpen')

  const bodyText = await page.locator('main').innerText()
  expect(bodyText).not.toContain('<div')
  expect(bodyText).not.toContain('grid cards')

  // All 10 children of /onderwerpen, each with a summary blurb.
  const cards = page.locator('.ak-child-cards__item')
  await expect(cards).toHaveCount(10)
  await expect(
    page.locator('.ak-child-cards__title', {
      hasText: 'Verantwoord datagebruik',
    })
  ).toBeVisible()
})

// Brok 3.2b: AR's own block styling for admonitions/expanders/tables --
// see frontend/app/assets/styles/_algoritmekader_content.scss. Not
// Material's colour-bar-plus-icon style -- AR's own `.well`-family tints.

test('a "tip" admonition gets a visible, non-transparent background', async ({
  page,
}) => {
  // levenscyclus/ontwerp.md has two real "!!! tip" admonitions in its
  // source -- verified against the file, not assumed.
  await page.goto('/nl/algoritmekader/levenscyclus/ontwerp')
  const admonition = page.locator('main .admonition.tip').first()
  await expect(admonition).toBeVisible()
  await expect(admonition.locator('.admonition-title')).toHaveText('Tip')

  const background = await admonition.evaluate(
    (el) => getComputedStyle(el).backgroundColor
  )
  // #e4f0ef
  expect(background).toBe('rgb(228, 240, 239)')
})

test('an expander opens and closes via click and via keyboard', async ({
  page,
}) => {
  // 7-mon-08-test-weerbaarheid-tegen-aanvallen.md has a real
  // "??? expander" block -- pymdownx.details renders it as a native
  // <details class="expander"><summary>, no JS added for this.
  await page.goto(
    '/nl/algoritmekader/voldoen-aan-wetten-en-regels/maatregelen/7-mon-08-test-weerbaarheid-tegen-aanvallen'
  )
  const details = page.locator('main details.expander').first()
  await expect(details).toBeVisible()
  await expect(details).not.toHaveAttribute('open', '')

  const background = await details.evaluate(
    (el) => getComputedStyle(el).backgroundColor
  )
  expect(background).not.toBe('rgba(0, 0, 0, 0)')

  const summary = details.locator('summary').first()
  await summary.click()
  await expect(details).toHaveAttribute('open', '')

  await summary.click()
  await expect(details).not.toHaveAttribute('open', '')

  // Native <details> keyboard support: Enter on a focused <summary> toggles
  // it, with no JS added by this brok for that behaviour.
  await summary.focus()
  await page.keyboard.press('Enter')
  await expect(details).toHaveAttribute('open', '')
})

test('a table scrolls within itself on a narrow viewport, not the page', async ({
  page,
}) => {
  // onderwerpen/transparantie.md has a real pipe table -- one of the 5
  // pages with a table (brok 2.1's `tables` extension fix).
  await page.setViewportSize({ width: 375, height: 800 })
  await page.goto('/nl/algoritmekader/onderwerpen/transparantie')
  const table = page.locator('main table').first()
  await table.scrollIntoViewIfNeeded()
  await expect(table).toHaveCSS('overflow-x', 'auto')

  const pageScrollWidth = await page.evaluate(() => document.body.scrollWidth)
  expect(pageScrollWidth).toBeLessThanOrEqual(375)
})

test('a table header cell has scope="col" for screen readers', async ({
  page,
}) => {
  // WCAG 1.3.1 (Info and Relationships): a <th> needs to be programmatically
  // associated with its column, not just visually bold -- render_ak_markdown()
  // adds this via a treeprocessor (backend/app/infrastructure/rendering/
  // ak_markdown.py), matching DashboardTable.vue's existing scope="col"
  // pattern. AK pipe tables never have row headers, so every <th> gets it.
  await page.goto('/nl/algoritmekader/onderwerpen/transparantie')
  const headers = page.locator('main table th')
  await expect(headers.first()).toBeVisible()
  const count = await headers.count()
  for (let i = 0; i < count; i++) {
    await expect(headers.nth(i)).toHaveAttribute('scope', 'col')
  }
})

// Brok 3.2c: table of contents derived from body_html's own heading
// id-anchors -- see frontend/app/composables/useAkToc.ts.

test('a page with real headings and no hide_toc shows a working table of contents', async ({
  page,
}) => {
  // over-het-algoritmekader/over-het-algoritmekader.md has 5 real h2's and
  // no `hide: toc` in its frontmatter -- verified against the source file.
  await page.goto('/nl/algoritmekader/over-het-algoritmekader')
  const toc = page.locator('.ak-toc')
  await expect(toc).toBeVisible()

  const link = toc.getByRole('link', { name: 'Versie 2.5' })
  await expect(link).toHaveAttribute('href', '#versie-25')

  await expect(async () => {
    await link.click()
    await expect(page).toHaveURL(/#versie-25$/)
  }).toPass({ timeout: 10_000 })

  const heading = page.locator('#versie-25')
  await expect(heading).toBeInViewport()
})

test('a page with hide: toc set shows no table of contents', async ({
  page,
}) => {
  // levenscyclus/ontwerp.md sets `hide: [toc]` in its frontmatter -- already
  // used elsewhere in this suite for its admonitions, confirmed hide_toc.
  await page.goto('/nl/algoritmekader/levenscyclus/ontwerp')
  await expect(page.locator('main h2').first()).toBeVisible()
  await expect(page.locator('.ak-toc')).toHaveCount(0)
})

// Regression: index.md and levenscyclus/over-de-levenscyclus.md embed
// hand-authored raw HTML <a href="..."> link blocks instead of Markdown
// link syntax. The migration's link resolver originally only recognized
// `[text](file.md)` syntax, so every href in these raw HTML blocks kept its
// original file-relative path, which resolves to the wrong address on an AR
// route. Fixed during the migration; this guards the result.

test('every link on the AK home page navigates to a real page, not a 404', async ({
  page,
}) => {
  await page.goto('/nl/algoritmekader')

  const link = page.getByRole('link', {
    name: 'Tijdlijn: alle deadlines op een rij',
  })
  await expect(async () => {
    await link.click()
    await expect(page).toHaveURL(
      /\/nl\/algoritmekader\/ai-verordening\/tijdlijn-ai-verordening$/
    )
  }).toPass({ timeout: 10_000 })
  await expect(page.locator('h1').first()).toContainText('Tijdlijn')
})

test('a raw HTML link one folder up from a non-index page resolves correctly', async ({
  page,
}) => {
  // levenscyclus/over-de-levenscyclus.md's raw HTML hrefs (e.g.
  // "../ontwerp") are written relative to this page's own rendered URL
  // (one level deeper than its source file's folder, per MkDocs'
  // use_directory_urls) -- not relative to the source file tree.
  await page.goto('/nl/algoritmekader/levenscyclus/over-de-levenscyclus')
  const link = page.locator('.ak-body').getByRole('link', { name: 'Ontwerp' })
  await expect(async () => {
    await link.click()
    await expect(page).toHaveURL(/\/nl\/algoritmekader\/levenscyclus\/ontwerp$/)
  }).toPass({ timeout: 10_000 })
})

// Brok 3.4 (MVP): vereisten/maatregelen/hulpmiddelen tables + tags, replacing
// the list_*/tags* macro placeholders the ETL importer resolves. See
// the internal design notes, "3.4 — ... (MVP)" for what's in vs. out
// of scope (no filters/search, no Excel export, no Beslishulp integration).

test('a taxonomy-scoped page shows real vereisten and maatregelen tables', async ({
  page,
}) => {
  // levenscyclus/implementatie.md has `<!-- list_vereisten
  // levenscyclus/implementatie ... -->` and `<!-- list_maatregelen
  // levenscyclus/implementatie ... -->` -- both scoped to this
  // levenscyclus, both with rol/levenscyclus/onderwerp columns hidden.
  await page.goto('/nl/algoritmekader/levenscyclus/implementatie')

  const tables = page.locator('.ak-related-table table')
  await expect(tables).toHaveCount(2)

  const vereistenTable = tables.first()
  await expect(vereistenTable.locator('th')).toContainText([
    'Vereisten',
    'Wetgeving',
  ])
  await expect(vereistenTable.locator('tbody tr').first()).toBeVisible()

  const maatregelenTable = tables.nth(1)
  await expect(maatregelenTable.locator('th')).toHaveCount(1)
  await expect(maatregelenTable.locator('th')).toContainText('Maatregelen')
})

test('a relation-scoped table on a vereiste page shows only the linked maatregelen', async ({
  page,
}) => {
  // aia-00-verboden-AI-praktijken.md has `<!-- list_maatregelen
  // vereiste/aia-00-verboden-AI-praktijken ... -->` -- shows only maatregelen
  // with an outgoing relation to this exact vereiste, not every maatregel.
  await page.goto(
    '/nl/algoritmekader/voldoen-aan-wetten-en-regels/vereisten/aia-00-verboden-AI-praktijken'
  )
  const table = page.locator('.ak-related-table table')
  await expect(table).toBeVisible()
  const rowCount = await table.locator('tbody tr').count()
  expect(rowCount).toBeGreaterThan(0)
  expect(rowCount).toBeLessThan(20) // real corpus has ~85 maatregelen total
})

test('a hulpmiddel page shows its own reverse-relation tables', async ({
  page,
}) => {
  // ALTAI.md has `<!-- list_vereisten_on_maatregelen_page -->` and
  // `<!-- list_maatregelen_on_hulpmiddelen_page -->` -- simple 2-column
  // ID/title tables of this page's own vereiste:/maatregel: frontmatter,
  // no filters, no chip columns.
  await page.goto(
    '/nl/algoritmekader/voldoen-aan-wetten-en-regels/hulpmiddelen/ALTAI'
  )
  const tables = page.locator('.ak-related-simple-table table')
  await expect(tables).toHaveCount(2)
  await expect(tables.first().locator('th')).toContainText(['ID', 'Vereiste'])
  await expect(tables.nth(1).locator('th')).toContainText(['ID', 'Maatregel'])
})

test("default tags show the page's own levenscyclus/rollen/onderwerp", async ({
  page,
}) => {
  await page.goto(
    '/nl/algoritmekader/voldoen-aan-wetten-en-regels/hulpmiddelen/ALTAI'
  )
  const tags = page.locator('.ak-tags').first()
  await expect(tags).toContainText('Levenscyclus')
  await expect(tags).toContainText('Rollen')
  await expect(tags).toContainText('Onderwerp')
})

// Brok 3.7: canonical URL + meta description on every AK page.

test('a page sets a canonical link and a non-empty meta description', async ({
  page,
}) => {
  await page.goto('/nl/algoritmekader/onderwerpen/data')

  const canonical = page.locator('link[rel="canonical"]')
  await expect(canonical).toHaveAttribute(
    'href',
    /\/nl\/algoritmekader\/onderwerpen\/data$/
  )

  const description = await page
    .locator('meta[name="description"]')
    .getAttribute('content')
  expect(description).toBeTruthy()
})

test('the AK home page canonical link points at /nl/algoritmekader, not /nl/algoritmekader/index', async ({
  page,
}) => {
  await page.goto('/nl/algoritmekader')
  const canonical = page.locator('link[rel="canonical"]')
  await expect(canonical).toHaveAttribute('href', /\/nl\/algoritmekader$/)
})

test('ai-act tags exclude "niet van toepassing" values', async ({ page }) => {
  // aia-00's transparantieverplichting frontmatter is [geen-
  // transparantieverplichting, transparantieverplichting, niet-van-
  // toepassing] -- only the first two should render as badges.
  await page.goto(
    '/nl/algoritmekader/voldoen-aan-wetten-en-regels/vereisten/aia-00-verboden-AI-praktijken'
  )
  const aiActTags = page.locator('.ak-tags').nth(1)
  await expect(aiActTags).toContainText('Transparantieverplichting')
  const bodyText = await aiActTags.innerText()
  expect(bodyText).not.toContain('Niet van toepassing')
})

const WOORDENLIJST = '/nl/algoritmekader/soorten-algoritmes-en-ai/definities'

test('a glossary citation anchor resolves to the term it names', async ({
  page,
}) => {
  // Assistant citations link to /woordenlijst (GLOSSARY_PATH in
  // backend/app/crud/rag_chunk.py), which forwards to the page whose body
  // holds the ak-glossary-block.
  await page.goto(WOORDENLIJST)

  const firstTerm = page.locator('dl dt').first()
  await expect(firstTerm).toBeVisible()

  const anchor = await firstTerm.getAttribute('id')
  expect(anchor).toBeTruthy()

  // The id carries the term id as a suffix -- that is what keeps 'Awb' and
  // 'AWB' apart, and what the citation URL is built from.
  expect(anchor).toMatch(/-\d+$/)

  await page.goto(`${WOORDENLIJST}#${anchor}`)
  await expect(page.locator(`dt[id="${anchor}"]`)).toBeVisible()
})

test('the woordenlijst URL forwards to the page holding the list, anchor kept', async ({
  page,
}) => {
  await page.goto(WOORDENLIJST)
  const anchor = await page.locator('dl dt').first().getAttribute('id')

  await page.goto(`/nl/algoritmekader/woordenlijst#${anchor}`)

  await expect(page).toHaveURL(`${WOORDENLIJST}#${anchor}`)
  await expect(page.locator(`dt[id="${anchor}"]`)).toBeVisible()
  await expect(page.locator('.breadcrumb')).toContainText('Woordenlijst')
})
