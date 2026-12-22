export function formatTodayDateStamp(
  t: (key: string) => string,
  locale: string
): string {
  const now = new Date()
  const weekDayLabel = t(`weekDays.${now.getDay() + 1}`)
  const monthLabel = t(`months.${now.getMonth() + 1}`)
  const day = now.getDate()
  const year = now.getFullYear()
  if (locale === 'en') {
    return `${weekDayLabel} ${monthLabel} ${day} ${year}`
  }
  return `${weekDayLabel.charAt(0).toUpperCase()}${weekDayLabel.slice(1)} ${day} ${monthLabel} ${year}`
}
