import { afterEach, describe, expect, it, vi } from 'vitest'
import { createI18n } from 'vue-i18n'

import nl from '../../../locales/nl.json'
import { formatTodayDateStamp } from '../../../app/utils/date-stamp'
import { formatMonthLabel } from '../../../app/utils/format-month'

const { t } = createI18n({
  legacy: false,
  locale: 'nl',
  messages: { nl },
}).global

describe('formatTodayDateStamp', () => {
  afterEach(() => vi.useRealTimers())

  it('writes a Dutch date with the weekday capitalised', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 8, 21, 12)) // maandag 21 september 2026
    expect(formatTodayDateStamp(t, 'nl')).toBe('Maandag 21 september 2026')
  })

  it('maps Sunday, getDay() 0, to the first weekday key', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 0, 4, 12)) // zondag 4 januari 2026
    expect(formatTodayDateStamp(t, 'nl')).toBe('Zondag 4 januari 2026')
  })

  it('puts the month before the day in English, uncapitalised', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 8, 21, 12))
    expect(formatTodayDateStamp(t, 'en')).toBe('maandag september 21 2026')
  })
})

describe('formatMonthLabel', () => {
  it('turns the backend month id into a month name and year', () => {
    expect(formatMonthLabel('6-2025', t)).toBe('juni 2025')
    expect(formatMonthLabel('12-2024', t)).toBe('december 2024')
  })

  it('shows only the month when there is no year part', () => {
    expect(formatMonthLabel('3', t)).toBe('maart')
  })

  it('falls back to the raw value when there is no month part', () => {
    expect(formatMonthLabel('', t)).toBe('')
  })
})
