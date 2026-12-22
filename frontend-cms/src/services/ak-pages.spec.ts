import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'
import {
  getPages,
  getPage,
  getRevisions,
  getRevision,
  saveRevision,
  updateMetadata,
  createPreviewLink,
  publishRevision,
  getUnpublishPreview,
  unpublishPage,
  createPage,
  movePage,
  renamePage,
  reorderPages,
  getDeletePreview,
  deletePage,
  getTaxonomy,
  getUrnCodes,
  getClassification,
  updateTerms,
  updateRelations,
  getGlossaryTerms,
  createGlossaryTerm,
  updateGlossaryTerm,
  deleteGlossaryTerm,
  getTableRows,
  getRelatedRows,
  getTables,
  getTypeChangePreview,
  changePageType,
} from './ak-pages'

vi.mock('axios')

describe('ak-pages service', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(axios).mockResolvedValue({ data: {} } as never)
  })

  it('getPages → GET cms/ak/pages', async () => {
    await getPages()
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ak/pages',
    })
  })

  it('getPage → GET cms/ak/pages/{id}', async () => {
    await getPage(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ak/pages/1',
    })
  })

  it('getRevisions → GET cms/ak/pages/{id}/revisions', async () => {
    await getRevisions(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ak/pages/1/revisions',
    })
  })

  it('getRevision → GET cms/ak/pages/{id}/revisions/{revisionId}', async () => {
    await getRevision(1, 2)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ak/pages/1/revisions/2',
    })
  })

  it('saveRevision → POST cms/ak/pages/{id}/revisions with body', async () => {
    const revision = { body: 'inhoud' }
    await saveRevision(1, revision as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ak/pages/1/revisions',
      data: revision,
    })
  })

  it('updateMetadata → PUT cms/ak/pages/{id} with body', async () => {
    const metadata = { title: 'Titel' }
    await updateMetadata(1, metadata as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'PUT',
      url: 'cms/ak/pages/1',
      data: metadata,
    })
  })

  it('createPreviewLink → POST cms/ak/pages/{id}/preview-link with title and body', async () => {
    await createPreviewLink(1, { title: 'Titel', body: '# Kop' })
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ak/pages/1/preview-link',
      data: { title: 'Titel', body: '# Kop' },
    })
  })

  it('publishRevision → POST cms/ak/pages/{id}/publish with revision_id', async () => {
    await publishRevision(1, 2)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ak/pages/1/publish',
      data: { revision_id: 2 },
    })
  })

  it('getUnpublishPreview → GET cms/ak/pages/{id}/unpublish-preview', async () => {
    await getUnpublishPreview(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ak/pages/1/unpublish-preview',
    })
  })

  it('unpublishPage → POST cms/ak/pages/{id}/unpublish', async () => {
    await unpublishPage(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ak/pages/1/unpublish',
    })
  })

  it('createPage → POST cms/ak/pages with body', async () => {
    const page = { parent_id: null, slug: 'nieuw' }
    await createPage(page as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ak/pages',
      data: page,
    })
  })

  it('movePage → POST cms/ak/pages/{id}/move with body', async () => {
    const move = { parent_id: 3, position: 0 }
    await movePage(1, move as never)
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ak/pages/1/move',
      data: move,
    })
  })

  it('renamePage → POST cms/ak/pages/{id}/rename with slug', async () => {
    await renamePage(1, 'nieuwe-slug')
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ak/pages/1/rename',
      data: { slug: 'nieuwe-slug' },
    })
  })

  it('reorderPages → POST cms/ak/pages/reorder with parent_id and ordered_ids', async () => {
    await reorderPages(3, [1, 2])
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ak/pages/reorder',
      data: { parent_id: 3, ordered_ids: [1, 2] },
    })
  })

  it('reorderPages → allows a null parent_id (root level)', async () => {
    await reorderPages(null, [1, 2])
    expect(axios).toHaveBeenCalledWith({
      method: 'POST',
      url: 'cms/ak/pages/reorder',
      data: { parent_id: null, ordered_ids: [1, 2] },
    })
  })

  it('getDeletePreview → GET cms/ak/pages/{id}/delete-preview', async () => {
    await getDeletePreview(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'cms/ak/pages/1/delete-preview',
    })
  })

  it('deletePage → DELETE cms/ak/pages/{id}', async () => {
    await deletePage(1)
    expect(axios).toHaveBeenCalledWith({
      method: 'DELETE',
      url: 'cms/ak/pages/1',
    })
  })

  const term = { term: 'AI', definition: 'Artificiële intelligentie' }

  it.each([
    [
      'getTaxonomy',
      () => getTaxonomy(),
      { method: 'GET', url: 'cms/ak/taxonomy' },
    ],
    [
      'getUrnCodes',
      () => getUrnCodes('VEREISTE'),
      {
        method: 'GET',
        url: 'cms/ak/urn-codes',
        params: { page_type: 'VEREISTE' },
      },
    ],
    [
      'getClassification',
      () => getClassification(1),
      { method: 'GET', url: 'cms/ak/pages/1/classification' },
    ],
    [
      'updateTerms',
      () => updateTerms(1, [2, 3]),
      {
        method: 'PUT',
        url: 'cms/ak/pages/1/terms',
        data: { term_ids: [2, 3] },
      },
    ],
    [
      'updateRelations',
      () => updateRelations(1, 'MAATREGEL', [4]),
      {
        method: 'PUT',
        url: 'cms/ak/pages/1/relations',
        data: { relation_type: 'MAATREGEL', to_page_ids: [4] },
      },
    ],
    [
      'getGlossaryTerms',
      () => getGlossaryTerms(),
      { method: 'GET', url: 'cms/ak/glossary' },
    ],
    [
      'createGlossaryTerm',
      () => createGlossaryTerm(term),
      { method: 'POST', url: 'cms/ak/glossary', data: term },
    ],
    [
      'updateGlossaryTerm',
      () => updateGlossaryTerm(5, term),
      { method: 'PUT', url: 'cms/ak/glossary/5', data: term },
    ],
    [
      'deleteGlossaryTerm',
      () => deleteGlossaryTerm(5),
      { method: 'DELETE', url: 'cms/ak/glossary/5' },
    ],
    [
      'getTableRows',
      () => getTableRows({ page_type: 'VEREISTE', taxonomy_type: 'ROL' }),
      {
        method: 'GET',
        url: 'cms/ak/table-rows',
        params: { page_type: 'VEREISTE', taxonomy_type: 'ROL' },
      },
    ],
    [
      'getRelatedRows',
      () => getRelatedRows(1, 'HULPMIDDEL'),
      {
        method: 'GET',
        url: 'cms/ak/pages/1/related',
        params: { relation_type: 'HULPMIDDEL' },
      },
    ],
    ['getTables', () => getTables(), { method: 'GET', url: 'cms/ak/tables' }],
    [
      'getTypeChangePreview without a form code',
      () => getTypeChangePreview(1, 'MAATREGEL'),
      {
        method: 'GET',
        url: 'cms/ak/pages/1/type-change-preview',
        params: { page_type: 'MAATREGEL' },
      },
    ],
    [
      'getTypeChangePreview with the form code, also an empty one',
      () => getTypeChangePreview(1, 'MAATREGEL', ''),
      {
        method: 'GET',
        url: 'cms/ak/pages/1/type-change-preview',
        params: { page_type: 'MAATREGEL', urn: '' },
      },
    ],
    [
      'changePageType',
      () => changePageType(1, 'PAGE'),
      {
        method: 'PUT',
        url: 'cms/ak/pages/1/type',
        data: { page_type: 'PAGE' },
      },
    ],
  ])('%s sends the right request', async (_name, call, expected) => {
    await call()
    expect(axios).toHaveBeenCalledWith(expected)
  })
})
