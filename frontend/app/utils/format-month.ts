// The dashboard backend returns months as "m-yyyy" (e.g. "6-2025"). Render a
// localised "<month> <year>" label (e.g. "juni 2025"), reused by the trend
// chart, the period selector and anywhere a month id is shown to the user.
export const formatMonthLabel = (
  date: string,
  t: (key: string) => string
): string => {
  const [month, year] = date.split('-')
  const monthName = month ? t(`months.${month}`) : date
  return year ? `${monthName} ${year}` : monthName
}
