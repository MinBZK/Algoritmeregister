import { describe, it, expect } from 'vitest'
import { formatDate, formatDateTime } from '../../src/utils/datetime'

describe('formatDate', () => {
  it('formats a Date object as d-M-yyyy', () => {
    // Use a fixed UTC date and construct locally to avoid tz issues in the test
    const date = new Date(2024, 0, 5) // Jan 5 2024 local time
    expect(formatDate(date)).toBe('5-1-2024')
  })

  it('formats a date string', () => {
    // ISO string — browser parses as local time when no time component
    const result = formatDate('2023-12-25')
    expect(result).toMatch(/25-12-2023/)
  })

  it('returns double-digit day and month without zero-padding', () => {
    const date = new Date(2024, 9, 31) // Oct 31 2024
    expect(formatDate(date)).toBe('31-10-2024')
  })
})

describe('formatDateTime', () => {
  it('formats a Date object as d-M-yyyy H:mm', () => {
    const date = new Date(2024, 0, 5, 14, 7) // Jan 5 2024 14:07
    expect(formatDateTime(date)).toBe('5-1-2024 14:07')
  })

  it('formats a date string including time', () => {
    const result = formatDateTime(new Date(2023, 11, 25, 9, 0)) // Dec 25 2023 09:00
    expect(result).toBe('25-12-2023 9:00')
  })
})
