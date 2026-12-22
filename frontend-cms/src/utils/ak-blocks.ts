// Reads and writes the table placeholders in an AK page body. The public site
// parses the same markup in frontend/app/composables/useAkBodySegments.ts, so
// both must agree on the shape below.

import type {
  AkChangeablePageType,
  AkTableItemType,
  AkTableLocation,
} from '@/types/ak'

export type AkTableColumn = 'wetcode' | 'rol' | 'levenscyclus' | 'onderwerp'

export type AkListBlockScope =
  | { kind: 'taxonomy'; taxonomyType: string; value: string }
  | { kind: 'relation'; targetPath: string }

export interface AkListBlockConfig {
  pageType: AkTableItemType
  hiddenColumns: AkTableColumn[]
  scope?: AkListBlockScope
  filters?: boolean
  export?: boolean
}

export interface AkRelatedBlockConfig {
  relationType: 'VEREISTE' | 'MAATREGEL'
}

export type AkTableBlockInput =
  | { kind: 'list'; config: AkListBlockConfig }
  | { kind: 'related'; config: AkRelatedBlockConfig }
  | { kind: 'glossary' }

export type AkTableBlock = (
  AkTableBlockInput | { kind: 'invalid'; blockClass: 'list' | 'related' }
) & { start: number; end: number; raw: string }

const BLOCK_RE =
  /<div class="ak-(list-block|related-block|glossary-block)"([^>]*)>\s*<\/div>/g
const DATA_CONFIG_RE = /data-config='([^']*)'/

export const TABLE_ITEM_TYPES: readonly string[] = [
  'VEREISTE',
  'MAATREGEL',
  'HULPMIDDEL',
]

export const isTableItemType = (type: string): type is AkTableItemType =>
  TABLE_ITEM_TYPES.includes(type)

function isListConfig(value: unknown): value is AkListBlockConfig {
  const config = value as AkListBlockConfig | null
  return (
    !!config &&
    isTableItemType(config.pageType) &&
    Array.isArray(config.hiddenColumns)
  )
}

function isRelatedConfig(value: unknown): value is AkRelatedBlockConfig {
  const config = value as AkRelatedBlockConfig | null
  return (
    !!config &&
    (config.relationType === 'VEREISTE' || config.relationType === 'MAATREGEL')
  )
}

function parseConfig(attrs: string): unknown {
  const json = DATA_CONFIG_RE.exec(attrs)?.[1]
  if (json === undefined) return null
  try {
    return JSON.parse(json)
  } catch {
    return null
  }
}

export function findTableBlocks(body: string): AkTableBlock[] {
  return [...body.matchAll(BLOCK_RE)].map((match) => {
    const start = match.index ?? 0
    const position = { start, end: start + match[0].length, raw: match[0] }
    if (match[1] === 'glossary-block') return { kind: 'glossary', ...position }
    const config = parseConfig(match[2] ?? '')
    if (match[1] === 'list-block') {
      return isListConfig(config)
        ? { kind: 'list', config, ...position }
        : { kind: 'invalid', blockClass: 'list', ...position }
    }
    return isRelatedConfig(config)
      ? { kind: 'related', config, ...position }
      : { kind: 'invalid', blockClass: 'related', ...position }
  })
}

// The attribute is single-quoted, so an apostrophe in a value (a page path
// or a term slug) is written as its JSON escape; JSON.parse reads it back.
export function serializeTableBlock(block: AkTableBlockInput): string {
  if (block.kind === 'glossary') return '<div class="ak-glossary-block"></div>'
  const json = JSON.stringify(block.config).replace(/'/g, '\\u0027')
  const blockClass =
    block.kind === 'list' ? 'ak-list-block' : 'ak-related-block'
  return `<div class="${blockClass}" data-config='${json}'></div>`
}

export function replaceBlock(
  body: string,
  block: Pick<AkTableBlock, 'start' | 'end'>,
  replacement: string
): string {
  return body.slice(0, block.start) + replacement + body.slice(block.end)
}

function trimNewlines(text: string, side: 'start' | 'end'): string {
  let start = 0
  let end = text.length
  if (side === 'start') while (text[start] === '\n') start++
  else while (end > 0 && text[end - 1] === '\n') end--
  return text.slice(start, end)
}

export function removeBlock(
  body: string,
  block: Pick<AkTableBlock, 'start' | 'end'>
): string {
  const before = trimNewlines(body.slice(0, block.start), 'end')
  const after = trimNewlines(body.slice(block.end), 'start')
  if (!before) return after
  if (!after) return before
  return `${before}\n\n${after}`
}

export const PAGE_TYPE_LABELS: Record<AkTableItemType, string> = {
  VEREISTE: 'Vereisten',
  MAATREGEL: 'Maatregelen',
  HULPMIDDEL: 'Hulpmiddelen',
}

export const ITEM_LABELS: Record<
  AkTableItemType,
  { one: string; thisItem: string; newItem: string }
> = {
  VEREISTE: {
    one: 'Vereiste',
    thisItem: 'Deze vereiste',
    newItem: 'Nieuwe vereiste',
  },
  MAATREGEL: {
    one: 'Maatregel',
    thisItem: 'Deze maatregel',
    newItem: 'Nieuwe maatregel',
  },
  HULPMIDDEL: {
    one: 'Hulpmiddel',
    thisItem: 'Dit hulpmiddel',
    newItem: 'Nieuw hulpmiddel',
  },
}

export const PAGE_KINDS: Record<
  AkChangeablePageType,
  { label: string; effect: string }
> = {
  PAGE: {
    label: 'Gewone pagina',
    effect: 'Staat in geen enkele tabel; verschijnt in de zijbalk-navigatie.',
  },
  VEREISTE: {
    label: 'Vereiste',
    effect: 'Verschijnt in de vereistentabellen; krijgt Code en Classificatie.',
  },
  MAATREGEL: {
    label: 'Maatregel',
    effect:
      'Verschijnt in de maatregelentabellen; krijgt Code, Classificatie en "Hoort bij vereisten".',
  },
  HULPMIDDEL: {
    label: 'Hulpmiddel',
    effect:
      'Verschijnt in de hulpmiddelentabellen; krijgt Classificatie en "Hoort bij maatregelen/vereisten".',
  },
}

export const kindLabel = (type: string): string =>
  PAGE_KINDS[type as AkChangeablePageType]?.label ?? 'Overzicht'

export const COLUMN_LABELS: Record<AkTableColumn, string> = {
  wetcode: 'Wetgeving',
  rol: 'Rollen',
  levenscyclus: 'Levenscyclus',
  onderwerp: 'Onderwerpen',
}

export const AXIS_LABELS: Record<string, string> = {
  ROL: 'Rollen',
  LEVENSCYCLUS: 'Levenscyclus',
  ONDERWERP: 'Onderwerpen',
  CATEGORIE: 'Categorie',
  SOORT_TOEPASSING: 'Soort toepassing',
  RISICOGROEP: 'Risicogroep',
  ROL_AI_ACT: 'Rol (AI-verordening)',
  TRANSPARANTIEVERPLICHTING: 'Transparantieverplichting',
  SYSTEEMRISICO: 'Systeemrisico',
  OPEN_SOURCE: 'Open source',
  STATUS_VEREISTE: 'Status',
}

export function describeTableBlock(
  block: AkTableBlock,
  pageAllowsExport: boolean,
  termLabel: (taxonomyType: string, slug: string) => string = (_, slug) => slug
): string {
  if (block.kind === 'invalid') {
    return 'Ongeldige tabel: de instellingen kunnen niet gelezen worden'
  }
  if (block.kind === 'glossary') {
    return 'Woordenlijst · alle begrippen uit de database'
  }
  if (block.kind === 'related') {
    return `${PAGE_TYPE_LABELS[block.config.relationType]} waar deze pagina naar verwijst`
  }
  const { config } = block
  const parts = [PAGE_TYPE_LABELS[config.pageType]]
  if (config.scope?.kind === 'taxonomy') {
    parts.push(
      `alleen ${AXIS_LABELS[config.scope.taxonomyType] ?? config.scope.taxonomyType} = ${termLabel(config.scope.taxonomyType, config.scope.value)}`
    )
  } else if (config.scope?.kind === 'relation') {
    parts.push(`alleen gekoppeld aan ${config.scope.targetPath}`)
  }
  parts.push(`filters ${(config.filters ?? true) ? 'aan' : 'uit'}`)
  parts.push(`export ${(config.export ?? pageAllowsExport) ? 'aan' : 'uit'}`)
  return parts.join(' · ')
}

export interface AkAssignedTerm {
  taxonomy_type: string
  slug: string
  label: string
}

export const THEME_AXES: readonly string[] = [
  'ROL',
  'LEVENSCYCLUS',
  'ONDERWERP',
]

export function tablesContaining(
  pageType: string,
  terms: AkAssignedTerm[],
  relationPaths: string[],
  tables: AkTableLocation[]
): AkTableLocation[] {
  return tables.filter((table) => {
    if (table.page_type !== pageType) return false
    if (table.scope_kind === 'taxonomy') {
      return terms.some(
        (term) =>
          term.taxonomy_type === table.taxonomy_type &&
          term.slug === table.taxonomy_value
      )
    }
    if (table.scope_kind === 'relation') {
      return relationPaths.includes(table.relation_target_path ?? '')
    }
    return true
  })
}

export function labelsWithoutTable(
  pageType: string,
  terms: AkAssignedTerm[],
  tables: AkTableLocation[]
): AkAssignedTerm[] {
  return terms.filter(
    (term) =>
      THEME_AXES.includes(term.taxonomy_type) &&
      !tables.some(
        (table) =>
          table.page_type === pageType &&
          table.scope_kind === 'taxonomy' &&
          table.taxonomy_type === term.taxonomy_type &&
          table.taxonomy_value === term.slug
      )
  )
}
