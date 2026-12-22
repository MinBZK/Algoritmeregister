import { describe, expect, it } from 'vitest'
import type { AkTableLocation } from '@/types/ak'
import {
  describeTableBlock,
  findTableBlocks,
  labelsWithoutTable,
  tablesContaining,
  removeBlock,
  replaceBlock,
  serializeTableBlock,
} from './ak-blocks'

const IMPORTED = `<div class="ak-list-block" data-config='{"pageType": "VEREISTE", "hiddenColumns": []}'></div>`

describe('findTableBlocks', () => {
  it('reads a block the importer wrote, with its position', () => {
    const body = `Intro\n\n${IMPORTED}\n\n## Wetten`

    const [block] = findTableBlocks(body)

    expect(block).toMatchObject({
      kind: 'list',
      config: { pageType: 'VEREISTE', hiddenColumns: [] },
    })
    expect(body.slice(block.start, block.end)).toBe(IMPORTED)
  })

  it('reads a related block', () => {
    const [block] = findTableBlocks(
      `<div class="ak-related-block" data-config='{"relationType": "MAATREGEL"}'></div>`
    )
    expect(block).toMatchObject({
      kind: 'related',
      config: { relationType: 'MAATREGEL' },
    })
  })

  it('flags broken JSON or an unknown page type as invalid instead of dropping it', () => {
    const blocks = findTableBlocks(
      `<div class="ak-list-block" data-config='{"pageType": "VEREIS'></div>\n` +
        `<div class="ak-list-block" data-config='{"pageType": "BEGRIP", "hiddenColumns": []}'></div>`
    )
    expect(blocks.map((b) => b.kind)).toEqual(['invalid', 'invalid'])
  })

  it('reads the glossary block, which has no config', () => {
    const [block] = findTableBlocks(
      `Intro

<div class="ak-glossary-block"></div>`
    )
    expect(block).toMatchObject({ kind: 'glossary' })
    expect(describeTableBlock(block, false)).toBe(
      'Woordenlijst · alle begrippen uit de database'
    )
    expect(serializeTableBlock({ kind: 'glossary' })).toBe(block.raw)
  })

  it('ignores the tags block', () => {
    expect(
      findTableBlocks(
        '<div class="ak-tags-block" data-variant="default"></div>'
      )
    ).toEqual([])
  })
})

describe('serializeTableBlock', () => {
  it('round-trips through findTableBlocks', () => {
    const config = {
      pageType: 'MAATREGEL' as const,
      hiddenColumns: ['rol' as const],
      scope: {
        kind: 'taxonomy' as const,
        taxonomyType: 'LEVENSCYCLUS',
        value: 'ontwerp',
      },
      filters: false,
      export: true,
    }

    const [block] = findTableBlocks(
      serializeTableBlock({ kind: 'list', config })
    )

    expect(block).toMatchObject({ kind: 'list', config })
  })

  it('escapes an apostrophe so the single-quoted attribute stays intact', () => {
    const html = serializeTableBlock({
      kind: 'list',
      config: {
        pageType: 'VEREISTE',
        hiddenColumns: [],
        scope: { kind: 'relation', targetPath: "/o'neill" },
      },
    })

    const [block] = findTableBlocks(html)

    expect(block).toMatchObject({
      config: { scope: { targetPath: "/o'neill" } },
    })
  })
})

describe('replaceBlock / removeBlock', () => {
  const body = `Voor\n\n${IMPORTED}\n\nNa`
  const block = findTableBlocks(body)[0]

  it('replaces only the block', () => {
    expect(replaceBlock(body, block, 'X')).toBe('Voor\n\nX\n\nNa')
  })

  it('removes the block and keeps one blank line between the paragraphs', () => {
    expect(removeBlock(body, block)).toBe('Voor\n\nNa')
  })
})

describe('describeTableBlock', () => {
  it('falls back to the page export flag when the block does not set one', () => {
    const block = findTableBlocks(IMPORTED)[0]
    expect(describeTableBlock(block, true)).toBe(
      'Vereisten · filters aan · export aan'
    )
    expect(describeTableBlock(block, false)).toContain('export uit')
  })
})

const table = (overrides: Partial<AkTableLocation>): AkTableLocation => ({
  page_id: 1,
  page_title: 'Maatregelen',
  page_path: '/maatregelen',
  page_type: 'MAATREGEL',
  scope_kind: 'none',
  taxonomy_type: null,
  taxonomy_value: null,
  relation_target_path: null,
  ...overrides,
})

const TABLES = [
  table({ page_id: 1 }),
  table({
    page_id: 2,
    page_title: 'Fundamentele rechten',
    scope_kind: 'taxonomy',
    taxonomy_type: 'ONDERWERP',
    taxonomy_value: 'fundamentele-rechten',
  }),
  table({
    page_id: 3,
    page_title: 'AIA-01',
    scope_kind: 'relation',
    relation_target_path: '/vereisten/aia-01',
  }),
  table({ page_id: 4, page_type: 'VEREISTE' }),
]

const FR = {
  taxonomy_type: 'ONDERWERP',
  slug: 'fundamentele-rechten',
  label: 'Fundamentele rechten',
}
const INKOOP = {
  taxonomy_type: 'ONDERWERP',
  slug: 'publieke-inkoop',
  label: 'Publieke inkoop',
}
const CATEGORIE = { taxonomy_type: 'CATEGORIE', slug: 'x', label: 'X' }

describe('tablesContaining', () => {
  it('always includes the unscoped tables of the same type', () => {
    const ids = tablesContaining('MAATREGEL', [], [], TABLES).map(
      (t) => t.page_id
    )

    expect(ids).toEqual([1])
  })

  it('adds a taxonomy table when the page carries that label', () => {
    const ids = tablesContaining('MAATREGEL', [FR], [], TABLES).map(
      (t) => t.page_id
    )

    expect(ids).toEqual([1, 2])
  })

  it('adds a relation table when the page links to its target', () => {
    const ids = tablesContaining(
      'MAATREGEL',
      [],
      ['/vereisten/aia-01'],
      TABLES
    ).map((t) => t.page_id)

    expect(ids).toEqual([1, 3])
  })

  it('ignores tables of another type', () => {
    const ids = tablesContaining('VEREISTE', [FR], [], TABLES).map(
      (t) => t.page_id
    )

    expect(ids).toEqual([4])
  })
})

describe('labelsWithoutTable', () => {
  it('reports theme labels no table of this type shows', () => {
    expect(labelsWithoutTable('MAATREGEL', [FR, INKOOP], TABLES)).toEqual([
      INKOOP,
    ])
  })

  it('skips axes that never have a theme table', () => {
    expect(labelsWithoutTable('MAATREGEL', [CATEGORIE], TABLES)).toEqual([])
  })
})
