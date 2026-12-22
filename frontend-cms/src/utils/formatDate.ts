const shortDate = new Intl.DateTimeFormat('nl-NL', {
  day: 'numeric',
  month: 'short',
})
const shortDateWithYear = new Intl.DateTimeFormat('nl-NL', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})

/**
 * Compact date for lists: "Vandaag", "12 aug", or "12 aug 2025" once it is
 * not this year. Dutch short months end in a full stop ("aug."); the design
 * writes them without, so that is dropped.
 */
export function formatShortDate(
  value: string | null | undefined,
  now: Date = new Date()
): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  if (date.toDateString() === now.toDateString()) return 'Vandaag'
  const formatter =
    date.getFullYear() === now.getFullYear() ? shortDate : shortDateWithYear
  return formatter.format(date).replace('.', '')
}

/** Full date and time, for revision lists. */
export function formatDateTime(value: string): string {
  return new Date(value).toLocaleString('nl-NL')
}
