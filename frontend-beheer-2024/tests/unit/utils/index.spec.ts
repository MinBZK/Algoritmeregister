import { describe, it, expect, beforeEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import {
  arrayToggleValue,
  noOrgSelectedResponse,
  unknownError,
} from '@/utils/index'
import { useSnackbarStore } from '@/store/snackbar'

describe('arrayToggleValue', () => {
  it('adds the value when toggle is true and the array does not contain it', () => {
    expect(arrayToggleValue(['a', 'b'], true, 'c')).toEqual(['a', 'b', 'c'])
  })

  it('removes the value when toggle is false', () => {
    expect(arrayToggleValue(['a', 'b', 'c'], false, 'b')).toEqual(['a', 'c'])
  })

  it('deduplicates when adding a value already present', () => {
    expect(arrayToggleValue(['a', 'b'], true, 'a')).toEqual(['a', 'b'])
  })

  it('returns the original (filtered) array when removing a value that is absent', () => {
    expect(arrayToggleValue(['a', 'b'], false, 'c')).toEqual(['a', 'b'])
  })

  it('does not mutate the input array when adding', () => {
    const input = ['a', 'b']
    const result = arrayToggleValue(input, true, 'c')
    expect(input).toEqual(['a', 'b'])
    expect(result).not.toBe(input)
  })
})

describe('noOrgSelectedResponse', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('returns 400 + null data and pushes a snackbar notification', () => {
    const snackbar = useSnackbarStore()
    const result = noOrgSelectedResponse()

    // Caller contract: a 400-shaped "no data" response
    expect(result).toEqual({ status: 400, data: null })
    // Side effect: a notification was queued for the user
    expect(snackbar.activeItem).toBeDefined()
  })
})

describe('unknownError', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('pushes a generic error notification (no return value)', () => {
    const snackbar = useSnackbarStore()
    const result = unknownError()

    expect(result).toBeUndefined()
    expect(snackbar.activeItem).toBeDefined()
  })
})
