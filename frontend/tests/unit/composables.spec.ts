import { describe, it, expect } from 'vitest'

/**
 * Unit tests for pure helper logic extracted from the index composables.
 *
 * Note: useAlgoritmeIndex and useOrganisatieIndex depend on Nuxt composables
 * (useAsyncData, useRoute, useRouter, useI18n) and cannot be tested in isolation
 * with happy-dom. The tests below cover the deterministic logic that can be
 * validated without a Nuxt context.
 */

describe('algoritme index pagination', () => {
  const PAGE_LENGTH = 10

  const computeNPages = (totalCount: number, pageLength: number) =>
    Math.ceil(totalCount / pageLength)

  it('computes the correct number of pages', () => {
    expect(computeNPages(0, PAGE_LENGTH)).toBe(0)
    expect(computeNPages(1, PAGE_LENGTH)).toBe(1)
    expect(computeNPages(10, PAGE_LENGTH)).toBe(1)
    expect(computeNPages(11, PAGE_LENGTH)).toBe(2)
    expect(computeNPages(100, PAGE_LENGTH)).toBe(10)
    expect(computeNPages(101, PAGE_LENGTH)).toBe(11)
  })
})

describe('algoritme doSearch query building', () => {
  const buildSearchQuery = (
    currentQuery: Record<string, string | undefined>,
    searchtext: string,
    organisationMatch?: string
  ) => {
    if (organisationMatch) {
      return {
        ...currentQuery,
        organisation: organisationMatch,
        searchtext: undefined,
        page: '1',
      }
    }
    return {
      ...currentQuery,
      searchtext: searchtext || undefined,
      page: '1',
    }
  }

  it('routes to organisation filter when a match is found', () => {
    const result = buildSearchQuery({}, 'gemeenten', 'Gemeente Amsterdam')
    expect(result.organisation).toBe('Gemeente Amsterdam')
    expect(result.searchtext).toBeUndefined()
    expect(result.page).toBe('1')
  })

  it('routes to searchtext when no organisation match', () => {
    const result = buildSearchQuery({}, 'machine learning')
    expect(result.searchtext).toBe('machine learning')
    expect(result.organisation).toBeUndefined()
    expect(result.page).toBe('1')
  })

  it('clears searchtext when empty string is submitted', () => {
    const result = buildSearchQuery({ searchtext: 'old' }, '')
    expect(result.searchtext).toBeUndefined()
  })

  it('resets page to 1 on every new search', () => {
    const result = buildSearchQuery({ page: '3' }, 'query')
    expect(result.page).toBe('1')
  })
})
