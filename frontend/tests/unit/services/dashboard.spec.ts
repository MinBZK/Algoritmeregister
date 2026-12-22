import { describe, it, expect, vi, beforeEach } from 'vitest'

import dashboardService from '../../../services/dashboard'

const useFetchMock = vi.fn().mockResolvedValue({ data: { value: null } })
const fetchMock = vi.fn().mockResolvedValue({})
const runtimeConfigMock = vi.fn(() => ({
  public: { apiBaseUrl: 'http://api.test' },
}))

vi.stubGlobal('useFetch', useFetchMock)
vi.stubGlobal('$fetch', fetchMock)
vi.stubGlobal('useRuntimeConfig', runtimeConfigMock)

beforeEach(() => {
  useFetchMock.mockClear()
  fetchMock.mockClear()
})

describe('dashboard service', () => {
  it('getJoinedOrg → useFetch /organisation/joined-permonth', () => {
    dashboardService.getJoinedOrg()
    expect(useFetchMock).toHaveBeenCalledWith(
      '/organisation/joined-permonth',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getPublishedAlg → useFetch /algorithm/published-permonth', () => {
    dashboardService.getPublishedAlg()
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algorithm/published-permonth',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getJoinedOrgData → $fetch /organisation/joined-permonth', () => {
    dashboardService.getJoinedOrgData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/joined-permonth',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getPublishedAlgData → $fetch /algorithm/published-permonth', () => {
    dashboardService.getPublishedAlgData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/algorithm/published-permonth',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getPubCategoriesData → $fetch /algorithm/publication-categories/{lang}', () => {
    dashboardService.getPubCategoriesData('NLD' as never)
    expect(fetchMock).toHaveBeenCalledWith(
      '/algorithm/publication-categories/NLD',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getPublishingOrgData → $fetch /organisation/publishing-permonth', () => {
    dashboardService.getPublishingOrgData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/publishing-permonth',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getStatusTrendData → $fetch status-permonth and maps status→value', async () => {
    fetchMock.mockResolvedValueOnce([{ status: 'DRAFT', data: [] }])
    const result = await dashboardService.getStatusTrendData('NLD' as never)
    expect(fetchMock).toHaveBeenCalledWith(
      '/algorithm/status-permonth/NLD',
      expect.objectContaining({ method: 'GET' })
    )
    expect(result).toEqual([{ value: 'DRAFT', data: [] }])
  })

  it('getPubcatTrendData → $fetch publication-categories-permonth and maps category→value', async () => {
    fetchMock.mockResolvedValueOnce([{ category: 'ANDERS', data: [] }])
    const result = await dashboardService.getPubcatTrendData('NLD' as never)
    expect(fetchMock).toHaveBeenCalledWith(
      '/algorithm/publication-categories-permonth/NLD',
      expect.objectContaining({ method: 'GET' })
    )
    expect(result).toEqual([{ value: 'ANDERS', data: [] }])
  })

  it('getOrgTop20 → useFetch /organisation/top-20/{lang}', () => {
    dashboardService.getOrgTop20('NLD' as never)
    expect(useFetchMock).toHaveBeenCalledWith(
      '/organisation/top-20/NLD',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getPubCategories → useFetch /algorithm/publication-categories/{lang}', () => {
    dashboardService.getPubCategories('NLD' as never)
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algorithm/publication-categories/NLD',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getNationalOrgs → useFetch /algorithm/national-organisations/{lang}', () => {
    dashboardService.getNationalOrgs('NLD' as never)
    expect(useFetchMock).toHaveBeenCalledWith(
      '/algorithm/national-organisations/NLD',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getMunicipalityData → $fetch /organisation/municipalities', () => {
    dashboardService.getMunicipalityData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/municipalities',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getProvinceData → $fetch /organisation/provinces', () => {
    dashboardService.getProvinceData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/provinces',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getWaterAuthorityData → $fetch /organisation/water-authorities', () => {
    dashboardService.getWaterAuthorityData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/water-authorities',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getEnvironmentalServiceData → $fetch /organisation/environmental-services', () => {
    dashboardService.getEnvironmentalServiceData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/environmental-services',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getSafetyData → $fetch /organisation/safety-regions', () => {
    dashboardService.getSafetyData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/safety-regions',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getGGDRegionData → $fetch /organisation/ggd-regions', () => {
    dashboardService.getGGDRegionData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/ggd-regions',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getZboData → $fetch /organisation/zbo', () => {
    dashboardService.getZboData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/zbo',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getTaxCollaborationData → $fetch /organisation/tax-collaborations', () => {
    dashboardService.getTaxCollaborationData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/tax-collaborations',
      expect.objectContaining({ method: 'GET' })
    )
  })

  it('getJeugdzorgRegioData → $fetch /organisation/jeugdzorgregios', () => {
    dashboardService.getJeugdzorgRegioData()
    expect(fetchMock).toHaveBeenCalledWith(
      '/organisation/jeugdzorgregios',
      expect.objectContaining({ method: 'GET' })
    )
  })
})
