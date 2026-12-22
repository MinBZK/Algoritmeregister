import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'
import {
  getOverview,
  getField,
  getRevisions,
  getRevision,
  saveRevision,
  publishRevision,
  createGroup,
  updateGroup,
  deleteGroup,
  createField,
  deleteField,
} from './ar-content'

vi.mock('axios')

describe('ar-content service', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(axios).mockResolvedValue({ data: {} } as never)
  })

  it('getOverview → GET cms/ar/content', async () => {
    await getOverview()
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ar/content',
    })
  })

  it('getField → GET cms/ar/content/{id}', async () => {
    await getField(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ar/content/1',
    })
  })

  it('getRevisions → GET cms/ar/content/{id}/revisions', async () => {
    await getRevisions(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ar/content/1/revisions',
    })
  })

  it('getRevision → GET cms/ar/content/{id}/revisions/{revisionId}', async () => {
    await getRevision(1, 2)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ar/content/1/revisions/2',
    })
  })

  it('saveRevision → POST cms/ar/content/{id}/revisions with body', async () => {
    const revision = { body: 'inhoud' }
    await saveRevision(1, revision as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ar/content/1/revisions',
      data: revision,
    })
  })

  it('publishRevision → POST cms/ar/content/{id}/publish with revision_id', async () => {
    await publishRevision(1, 2)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ar/content/1/publish',
      data: { revision_id: 2 },
    })
  })

  it('createGroup → POST cms/ar/content/groups with body', async () => {
    const group = { title: 'Groep' }
    await createGroup(group as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ar/content/groups',
      data: group,
    })
  })

  it('updateGroup → PUT cms/ar/content/groups/{id} with body', async () => {
    const group = { title: 'Nieuwe titel' }
    await updateGroup(1, group as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: 'cms/ar/content/groups/1',
      data: group,
    })
  })

  it('deleteGroup → DELETE cms/ar/content/groups/{id}', async () => {
    await deleteGroup(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'DELETE',
      url: 'cms/ar/content/groups/1',
    })
  })

  it('createField → POST cms/ar/content/groups/{groupId}/fields with body', async () => {
    const field = { key: 'veld' }
    await createField(1, field as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ar/content/groups/1/fields',
      data: field,
    })
  })

  it('deleteField → DELETE cms/ar/content/fields/{id}', async () => {
    await deleteField(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'DELETE',
      url: 'cms/ar/content/fields/1',
    })
  })
})
