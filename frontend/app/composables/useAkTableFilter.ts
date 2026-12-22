export type AkFilterColumn<Row> = {
  key: string
  label: string
  values: (row: Row) => string[]
}

export type AkFilterSelection = Record<string, string[]>

const normalise = (text: string) =>
  text
    .toLocaleLowerCase('nl')
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')

export const filterOptions = <Row>(
  rows: Row[],
  column: AkFilterColumn<Row>
): string[] =>
  [...new Set(rows.flatMap((row) => column.values(row)))]
    .filter(Boolean)
    .sort((a, b) => a.localeCompare(b, 'nl'))

// OR within one column, AND across columns; the search matches any word
// order in the given searchable text.
export const filterRows = <Row>(
  rows: Row[],
  columns: AkFilterColumn<Row>[],
  selection: AkFilterSelection,
  search: string,
  searchText: (row: Row) => string
): Row[] => {
  const words = normalise(search).split(/\s+/).filter(Boolean)
  return rows.filter((row) => {
    const haystack = normalise(searchText(row))
    if (!words.every((word) => haystack.includes(word))) return false
    return columns.every((column) => {
      const chosen = selection[column.key] ?? []
      if (chosen.length === 0) return true
      const values = column.values(row)
      return chosen.some((value) => values.includes(value))
    })
  })
}

export type AkActiveFilter = { key: string; label: string; value: string }

export const SEARCH_FILTER_KEY = 'zoekterm'

// What the visitor has narrowed the table down by, one entry per removable
// chip; the search term comes first, then the columns in table order.
export const activeFilters = (
  columns: { key: string; label: string }[],
  selection: AkFilterSelection,
  search: string
): AkActiveFilter[] => [
  ...(search.trim()
    ? [{ key: SEARCH_FILTER_KEY, label: 'Zoekterm', value: search.trim() }]
    : []),
  ...columns.flatMap((column) =>
    (selection[column.key] ?? []).map((value) => ({
      key: column.key,
      label: column.label,
      value,
    }))
  ),
]

const FORMULA_START = /^[=+\-@\t\r]/

const csvCell = (value: string) => {
  const safe = FORMULA_START.test(value) ? `'${value}` : value
  return `"${safe.replace(/"/g, '""')}"`
}

const BOM = String.fromCharCode(0xfeff)

export const buildCsv = (header: string[], rows: string[][]): string =>
  BOM + [header, ...rows].map((row) => row.map(csvCell).join(';')).join('\r\n')

export const csvFileName = (name: string, now = new Date()) => {
  const pad = (n: number) => String(n).padStart(2, '0')
  const date = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
  return `Algoritmekader_${name}_${date}.csv`
}

export const downloadCsv = (fileName: string, csv: string) => {
  const url = URL.createObjectURL(
    new Blob([csv], { type: 'text/csv;charset=utf-8' })
  )
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
