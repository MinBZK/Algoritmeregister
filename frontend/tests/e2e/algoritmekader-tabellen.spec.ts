import fs from 'node:fs'
import { test, expect, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

// Acceptance criteria of the stories "Tabellen filteren op kolomwaarden" and
// "Overzicht exporteren naar CSV" (the internal design notes).
// Every overview table shares AkRelatedPagesTable.vue, so the vereisten
// overview proves the behaviour and the maatregelen overview proves it is
// generic.
const VEREISTEN = '/nl/algoritmekader/voldoen-aan-wetten-en-regels/vereisten'
const MAATREGELEN =
  '/nl/algoritmekader/voldoen-aan-wetten-en-regels/maatregelen'
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']

test.describe.configure({ mode: 'serial' })

const table = (page: Page) => page.locator('.ak-related-table').first()
const rows = (page: Page) => table(page).locator('tbody tr')
const columnFilter = (page: Page, label: string) =>
  table(page)
    .locator('thead')
    .getByRole('button', {
      name: new RegExp(`^${label}\\b`),
    })
const summary = (page: Page) => page.locator('.ak-table-toolbar__summary p')

async function open(page: Page, url = VEREISTEN) {
  await page.goto(url)
  await page.waitForLoadState('networkidle')
  await expect(rows(page).first()).toBeVisible()
}

// Retries the click itself (hydration race), same pattern as
// a11y-algoritmekader.spec.ts.
async function openFilter(page: Page, column: string) {
  const button = columnFilter(page, column)
  await expect(async () => {
    if ((await button.getAttribute('aria-expanded')) !== 'true') {
      await button.click()
    }
    await expect(button).toHaveAttribute('aria-expanded', 'true', {
      timeout: 1000,
    })
  }).toPass({ timeout: 10_000 })
}

async function choose(page: Page, column: string, value: string) {
  await openFilter(page, column)
  await page.getByRole('checkbox', { name: value, exact: true }).check()
  await page.keyboard.press('Escape')
}

async function cellTexts(page: Page, columnIndex: number) {
  return rows(page).locator(`td:nth-child(${columnIndex})`).allInnerTexts()
}

async function scan(page: Page, label: string) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(TAGS)
    .exclude('nuxt-devtools-frame')
    .exclude('vite-error-overlay')
    .analyze()
  const detail = violations
    .map((v) => `  ${v.id} [${v.impact}] — ${v.nodes[0]?.target.join(' ')}`)
    .join('\n')
  expect(violations, `${label}:\n${detail}`).toEqual([])
}

test.describe('Tabellen filteren op kolomwaarden', () => {
  test('AC1: Wetgeving = AI-verordening shows only matching vereisten', async ({
    page,
  }) => {
    await open(page)
    const total = await rows(page).count()

    await choose(page, 'Wetgeving', 'AI-verordening')

    const wetgeving = await cellTexts(page, 2)
    expect(wetgeving.length).toBeGreaterThan(0)
    expect(wetgeving.length).toBeLessThan(total)
    expect(new Set(wetgeving)).toEqual(new Set(['AI-verordening']))
  })

  test('AC2 + AC3: filters combine, show as chips and are removed one by one', async ({
    page,
  }) => {
    await open(page)
    const total = await rows(page).count()

    await choose(page, 'Wetgeving', 'AI-verordening')
    const afterWet = await rows(page).count()
    await choose(page, 'Rollen', 'Jurist')
    const afterBoth = await rows(page).count()
    expect(afterBoth).toBeLessThanOrEqual(afterWet)

    await expect(page.getByText('Actieve filters:')).toBeVisible()
    await expect(summary(page)).toHaveText(
      new RegExp(`${afterBoth}\\s+van de ${total} resultaten gevonden`)
    )
    await expect(columnFilter(page, 'Wetgeving')).toContainText('(1)')

    await page
      .getByRole('button', { name: 'Wetgeving: AI-verordening verwijderen' })
      .click()
    await expect(
      page.getByRole('button', { name: 'Rollen: Jurist verwijderen' })
    ).toBeVisible()
    expect(await rows(page).count()).toBeGreaterThanOrEqual(afterBoth)
  })

  test('AC4: zero results explain themselves and can be reset', async ({
    page,
  }) => {
    await open(page)
    const total = await rows(page).count()

    await page.getByLabel('Zoeken').fill('zzzz-bestaat-niet')

    await expect(rows(page)).toHaveCount(0)
    await expect(
      page.getByText('Geen vereisten gevonden met deze filters.')
    ).toBeVisible()
    await expect(
      page.getByRole('button', { name: 'Alle filters wissen' })
    ).toHaveCount(1)
    await page.getByRole('button', { name: 'Alle filters wissen' }).click()
    await expect(rows(page)).toHaveCount(total)
    await expect(page.getByLabel('Zoeken')).toBeFocused()
  })

  test('AC5: everything works with the keyboard alone', async ({ page }) => {
    await open(page)
    await openFilter(page, 'Wetgeving')
    await page.keyboard.press('Escape')

    await columnFilter(page, 'Wetgeving').focus()
    await page.keyboard.press('Enter')
    await expect(columnFilter(page, 'Wetgeving')).toHaveAttribute(
      'aria-expanded',
      'true'
    )
    await page.keyboard.press('Tab')
    await expect(page.getByRole('checkbox').first()).toBeFocused()
    await page.keyboard.press('Space')
    await page.keyboard.press('Escape')
    await expect(columnFilter(page, 'Wetgeving')).toBeFocused()
    await expect(columnFilter(page, 'Wetgeving')).toHaveAttribute(
      'aria-expanded',
      'false'
    )

    const chip = page.locator('.ak-table-toolbar__chip').first()
    await chip.focus()
    await page.keyboard.press('Enter')
    await expect(page.locator('.ak-table-toolbar__chip')).toHaveCount(0)
    await expect(page.getByLabel('Zoeken')).toBeFocused()
  })

  test('AC5: no axe violations in any filter state', async ({ page }) => {
    await open(page)
    await scan(page, 'default')

    await openFilter(page, 'Rollen')
    await scan(page, 'dropdown open')
    await page.keyboard.press('Escape')

    await choose(page, 'Wetgeving', 'AI-verordening')
    await scan(page, 'filters active')

    await page.getByLabel('Zoeken').fill('zzzz-bestaat-niet')
    await scan(page, 'zero results')
  })

  test('generic: the maatregelen overview filters the same way', async ({
    page,
  }) => {
    await open(page, MAATREGELEN)
    const total = await rows(page).count()
    const firstRol = await rows(page)
      .first()
      .locator('td:nth-child(2)')
      .innerText()

    await choose(page, 'Rollen', firstRol.split('; ')[0]!)

    expect(await rows(page).count()).toBeLessThanOrEqual(total)
    await expect(summary(page)).toContainText(`van de ${total} resultaten`)
  })
})

test.describe('Overzicht exporteren naar CSV', () => {
  async function download(page: Page) {
    const button = page.getByRole('button', {
      name: 'Exporteer vereisten (CSV)',
    })
    await button.focus()
    const [file] = await Promise.all([
      page.waitForEvent('download'),
      page.keyboard.press('Enter'),
    ])
    const csv = fs.readFileSync((await file.path())!, 'utf8')
    const text = csv.charCodeAt(0) === 0xfeff ? csv.slice(1) : csv
    return text.split('\r\n').map((line) => line.slice(1, -1).split('";"'))
  }

  test('AC1-3: the same columns and values as the table, started by keyboard', async ({
    page,
  }) => {
    await open(page)
    await choose(page, 'Wetgeving', 'AI-verordening')
    const visible = await rows(page).count()

    const [header, ...data] = await download(page)

    expect(header).toEqual([
      'Vereisten',
      'Wetgeving',
      'Rollen',
      'Levenscyclus',
      'Onderwerpen',
    ])
    const headers = await table(page).locator('thead th').allInnerTexts()
    expect(headers.map((text) => text.split(/[\n(,]/)[0]!.trim())).toEqual(
      header
    )
    expect(data).toHaveLength(visible)

    const firstRow = await rows(page).first().locator('td').allInnerTexts()
    expect(data[0]).toEqual(firstRow.map((text) => text.trim()))
    expect(data.every((row) => row[1] === 'AI-verordening')).toBe(true)
  })
})
