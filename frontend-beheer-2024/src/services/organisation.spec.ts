import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'
import {
  getOrganisations,
  createOrganisation,
  updateOrganisation,
  updateOrganisationOptIn,
  deleteOrganisation,
  getAltOrganisationNames,
} from './organisation'

vi.mock('axios')

describe('organisation service', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(axios).mockResolvedValue({ data: {} } as never)
  })

  it('getOrganisations → GET /organisation with query params', async () => {
    await getOrganisations({ limit: 50, q: 'X' })
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/organisation',
      params: { limit: 50, q: 'X' },
    })
  })

  it('createOrganisation → POST /organisation with body', async () => {
    const body = { name: 'Y', code: 'Y', org_id: 'y1', flow: 'ictu_last' }
    await createOrganisation(body as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: '/organisation',
      data: body,
    })
  })

  it('updateOrganisation → PUT /organisation/{id} with body', async () => {
    const body = { name: 'Z', code: 'Z', org_id: 'z1', flow: 'ictu_last' }
    await updateOrganisation('z1', body as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: '/organisation/z1',
      data: body,
    })
  })

  it('updateOrganisationOptIn → PUT /organisation/{id}/show_page/{change_to}', async () => {
    await updateOrganisationOptIn('z1', true)
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: '/organisation/z1/show_page/true',
    })
  })

  it('deleteOrganisation → DELETE /organisation/{id}', async () => {
    await deleteOrganisation('z1')
    expect(axios).toHaveBeenCalledWith({
      method: 'DELETE',
      url: '/organisation/z1',
    })
  })

  it('getAltOrganisationNames → GET /organisation/{code}/altnames', async () => {
    await getAltOrganisationNames('GMX')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: '/organisation/GMX/altnames',
    })
  })
})
