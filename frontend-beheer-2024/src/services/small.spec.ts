// Specs for the smaller single-purpose service files: flow, brokenlinks,
// nationalorganisations, c3po, downloads, organisationDetails, templates.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'
import { getFlowInstructions } from './flow'
import { getBrokenLinks } from './brokenlinks'
import { getNationalOrganisations } from './nationalorganisations'
import { postC3poRequest } from './c3po'
import { getFileOne, getFileMany } from './downloads'
import {
  getOrganisationDetails,
  updateOrganisationDetails,
} from './organisationDetails'
import { getTemplateList, getTemplate } from './templates'

vi.mock('axios')

const org = { org_id: 'gm0001' }

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(axios).mockResolvedValue({ data: {} } as never)
})

describe('flow service', () => {
  it('getFlowInstructions → GET /organisation/{org_id}/flow', async () => {
    await getFlowInstructions('gm0001')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/organisation/gm0001/flow',
    })
  })
})

describe('brokenlinks service', () => {
  it('getBrokenLinks → GET /broken-links/NLD for the register by default', async () => {
    await getBrokenLinks()
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/broken-links/NLD',
      params: { source: 'algoritmeregister' },
    })
  })

  it('getBrokenLinks → GET /broken-links/NLD for the Algoritmekader', async () => {
    await getBrokenLinks('algoritmekader')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/broken-links/NLD',
      params: { source: 'algoritmekader' },
    })
  })
})

describe('nationalorganisations service', () => {
  it('getNationalOrganisations → GET /algorithm/national-organisations/NLD', async () => {
    await getNationalOrganisations()
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/algorithm/national-organisations/NLD',
    })
  })
})

describe('c3po service', () => {
  it('postC3poRequest → POST /c3po/processing-request with text body', async () => {
    await postC3poRequest('hello')
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: '/c3po/processing-request',
      data: { text: 'hello' },
    })
  })
})

describe('downloads service', () => {
  it('getFileOne → GET /downloads/organizations/{org}/algorithms/{lars} with filetype param + blob responseType', async () => {
    await getFileOne(org as never, 'lars-1', 'pdf')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      responseType: 'blob',
      url: 'downloads/organizations/gm0001/algorithms/lars-1',
      params: { filetype: 'pdf' },
    })
  })

  it('getFileMany → GET /downloads/organizations/{org} with filetype param', async () => {
    await getFileMany(org as never, 'word')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      responseType: 'blob',
      url: 'downloads/organizations/gm0001',
      params: { filetype: 'word' },
    })
  })
})

describe('organisationDetails service', () => {
  it('getOrganisationDetails → GET /organisation-details/{id}', async () => {
    await getOrganisationDetails('gm0001')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/organisation-details/gm0001',
    })
  })

  it('updateOrganisationDetails → PUT /organisation-details/{id} with body', async () => {
    const body = { about: 'about', contact_info: 'email' }
    await updateOrganisationDetails('gm0001', body as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: '/organisation-details/gm0001',
      data: body,
    })
  })
})

describe('templates service', () => {
  it('getTemplateList → GET templates/{version}/{lang}', async () => {
    await getTemplateList('1.0', 'NLD' as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'templates/1.0/NLD',
    })
  })

  it('getTemplate → GET templates/{version}/{lang}/{id}', async () => {
    await getTemplate('1.0', 'tpl-1', 'NLD' as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'templates/1.0/NLD/tpl-1',
    })
  })
})
