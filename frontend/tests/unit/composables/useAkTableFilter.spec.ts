import { describe, it, expect } from 'vitest'

import {
  SEARCH_FILTER_KEY,
  activeFilters,
  buildCsv,
  csvFileName,
  filterOptions,
  filterRows,
  type AkFilterColumn,
} from '../../../app/composables/useAkTableFilter'

type Row = { title: string; rol: string[]; wet: string[] }

const rows: Row[] = [
  { title: 'Bias toetsen', rol: ['Ontwikkelaar', 'Jurist'], wet: ['AVG'] },
  {
    title: 'Logging bijhouden',
    rol: ['Projectleider'],
    wet: ['AI-verordening'],
  },
  { title: 'Menselijke controle', rol: ['Jurist'], wet: ['AI-verordening'] },
]

const columns: AkFilterColumn<Row>[] = [
  { key: 'rol', label: 'Rollen', values: (row) => row.rol },
  { key: 'wet', label: 'Wetgeving', values: (row) => row.wet },
]

const titles = (result: Row[]) => result.map((row) => row.title)

describe('filterRows', () => {
  it('returns everything without a search or selection', () => {
    expect(filterRows(rows, columns, {}, '', (r) => r.title)).toEqual(rows)
  })

  it('matches every search word, case- and accent-insensitive', () => {
    expect(
      titles(filterRows(rows, columns, {}, 'CONTRÔLE mens', (r) => r.title))
    ).toEqual(['Menselijke controle'])
  })

  it('ORs values within one column', () => {
    const result = filterRows(
      rows,
      columns,
      { rol: ['Projectleider', 'Ontwikkelaar'] },
      '',
      (r) => r.title
    )
    expect(titles(result)).toEqual(['Bias toetsen', 'Logging bijhouden'])
  })

  it('ANDs across columns', () => {
    const result = filterRows(
      rows,
      columns,
      { rol: ['Jurist'], wet: ['AI-verordening'] },
      '',
      (r) => r.title
    )
    expect(titles(result)).toEqual(['Menselijke controle'])
  })
})

describe('filterOptions', () => {
  it('lists distinct values, sorted', () => {
    expect(filterOptions(rows, columns[0]!)).toEqual([
      'Jurist',
      'Ontwikkelaar',
      'Projectleider',
    ])
  })
})

describe('buildCsv', () => {
  it('starts with a BOM, separates with semicolons and quotes every cell', () => {
    const csv = buildCsv(['Titel', 'Uitleg'], [['A "b"', 'c; d']])
    expect(csv.charCodeAt(0)).toBe(0xfeff)
    expect(csv.slice(1).split('\r\n')).toEqual([
      '"Titel";"Uitleg"',
      '"A ""b""";"c; d"',
    ])
  })

  it('neutralises cells a spreadsheet would run as a formula', () => {
    const csv = buildCsv(['x'], [['=HYPERLINK("e")'], ['+1'], ['-2'], ['@a']])
    expect(csv.split('\r\n').slice(1)).toEqual([
      `"'=HYPERLINK(""e"")"`,
      `"'+1"`,
      `"'-2"`,
      `"'@a"`,
    ])
  })
})

describe('csvFileName', () => {
  it('names the file after the table and the date', () => {
    expect(csvFileName('vereisten', new Date(2026, 9, 5))).toBe(
      'Algoritmekader_vereisten_2026-10-05.csv'
    )
  })
})

describe('activeFilters', () => {
  it('lists the search term first, then each chosen value per column', () => {
    expect(
      activeFilters(
        columns,
        { wet: ['AVG'], rol: ['Jurist', 'Ontwikkelaar'] },
        '  bias '
      )
    ).toEqual([
      { key: SEARCH_FILTER_KEY, label: 'Zoekterm', value: 'bias' },
      { key: 'rol', label: 'Rollen', value: 'Jurist' },
      { key: 'rol', label: 'Rollen', value: 'Ontwikkelaar' },
      { key: 'wet', label: 'Wetgeving', value: 'AVG' },
    ])
  })

  it('is empty without a search or selection', () => {
    expect(activeFilters(columns, { rol: [] }, '   ')).toEqual([])
  })
})
