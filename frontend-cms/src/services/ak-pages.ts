import { AxiosRequestConfig, AxiosResponse } from 'axios'
import { backendRequest } from '@/services'
import type {
  AkChangeablePageType,
  AkPageCmsTreeNode,
  AkPageCreateIn,
  AkPageDeletePreview,
  AkGlossaryTerm,
  AkGlossaryTermIn,
  AkPageClassification,
  AkPageForEditing,
  AkPageMetadataIn,
  AkPageMoveIn,
  AkPageMoveResult,
  AkPageRevision,
  AkPageRevisionSummary,
  AkPageTypeChangePreview,
  AkPageUnpublishPreview,
  AkRevisionSaveIn,
  AkTableItemType,
  AkTableLocation,
  AkTableRow,
  AkTaxonomyTerm,
  AkUrnCode,
  AkUrnPageType,
} from '@/types/ak'

// Backend routes live in backend/app/routers/cms.py, all behind
// Authoriser(AuthType.RoleOnly, role=Role.ContentEditor).

export function getPages(): Promise<AxiosResponse<AkPageCmsTreeNode[]>> {
  const request: AxiosRequestConfig = { method: 'GET', url: 'cms/ak/pages' }
  return backendRequest(request)
}

export function getPage(
  pageId: number
): Promise<AxiosResponse<AkPageForEditing>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ak/pages/${pageId}`,
  }
  return backendRequest(request)
}

export function getRevisions(
  pageId: number
): Promise<AxiosResponse<AkPageRevisionSummary[]>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ak/pages/${pageId}/revisions`,
  }
  return backendRequest(request)
}

/**
 * Full content of one past revision -- `getRevisions` leaves `body` out.
 * Used to load a past revision into the editor without publishing it.
 */
export function getRevision(
  pageId: number,
  revisionId: number
): Promise<AxiosResponse<AkPageRevision>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ak/pages/${pageId}/revisions/${revisionId}`,
  }
  return backendRequest(request)
}

/** Save a draft. Rejects with status 409 when another editor saved first. */
export function saveRevision(
  pageId: number,
  revision: AkRevisionSaveIn
): Promise<AxiosResponse<AkPageRevision>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: `cms/ak/pages/${pageId}/revisions`,
    data: revision,
  }
  return backendRequest(request)
}

export function updateMetadata(
  pageId: number,
  metadata: AkPageMetadataIn
): Promise<AxiosResponse<unknown>> {
  const request: AxiosRequestConfig = {
    method: 'PUT',
    url: `cms/ak/pages/${pageId}`,
    data: metadata,
  }
  return backendRequest(request)
}

/**
 * Store the editor's current (possibly unsaved) text as a short-lived
 * snapshot and get the public-site URL that shows it in the real layout.
 */
export function createPreviewLink(
  pageId: number,
  content: { title: string; body: string }
): Promise<AxiosResponse<{ url: string }>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: `cms/ak/pages/${pageId}/preview-link`,
    data: content,
  }
  return backendRequest(request)
}

/** Point the page at a revision -- immediately live. Also used to roll back. */
export function publishRevision(
  pageId: number,
  revisionId: number
): Promise<AxiosResponse<AkPageForEditing>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: `cms/ak/pages/${pageId}/publish`,
    data: { revision_id: revisionId },
  }
  return backendRequest(request)
}

/** How many live pages an unpublish would take offline, including children. */
export function getUnpublishPreview(
  pageId: number
): Promise<AxiosResponse<AkPageUnpublishPreview>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ak/pages/${pageId}/unpublish-preview`,
  }
  return backendRequest(request)
}

/**
 * Take a page and its whole subtree offline. Nothing is deleted -- every
 * revision stays intact, only `published_revision_id` is cleared, so a later
 * publish brings it straight back.
 */
export function unpublishPage(
  pageId: number
): Promise<AxiosResponse<AkPageUnpublishPreview>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: `cms/ak/pages/${pageId}/unpublish`,
  }
  return backendRequest(request)
}

// -- Tree management (brok 4.5) ---------------------------------------------

/** Create a page under a parent. Starts unpublished, so visitors see nothing. */
export function createPage(
  page: AkPageCreateIn
): Promise<AxiosResponse<AkPageForEditing>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: 'cms/ak/pages',
    data: page,
  }
  return backendRequest(request)
}

/**
 * Reparent and/or reposition a page. Rejects with 409 on a cycle (a page under
 * its own descendant) or a slug collision under the new parent.
 */
export function movePage(
  pageId: number,
  move: AkPageMoveIn
): Promise<AxiosResponse<AkPageMoveResult>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: `cms/ak/pages/${pageId}/move`,
    data: move,
  }
  return backendRequest(request)
}

/** Change the slug -- rewrites the URL of this page and its whole subtree. */
export function renamePage(
  pageId: number,
  slug: string
): Promise<AxiosResponse<AkPageMoveResult>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: `cms/ak/pages/${pageId}/rename`,
    data: { slug },
  }
  return backendRequest(request)
}

/** Set the sibling order under one parent. Returns the whole refreshed tree. */
export function reorderPages(
  parentId: number | null,
  orderedIds: number[]
): Promise<AxiosResponse<AkPageCmsTreeNode[]>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: 'cms/ak/pages/reorder',
    data: { parent_id: parentId, ordered_ids: orderedIds },
  }
  return backendRequest(request)
}

/** How many pages a delete would take with it -- ON DELETE CASCADE is silent. */
export function getDeletePreview(
  pageId: number
): Promise<AxiosResponse<AkPageDeletePreview>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ak/pages/${pageId}/delete-preview`,
  }
  return backendRequest(request)
}

export function deletePage(
  pageId: number
): Promise<AxiosResponse<AkPageDeletePreview>> {
  const request: AxiosRequestConfig = {
    method: 'DELETE',
    url: `cms/ak/pages/${pageId}`,
  }
  return backendRequest(request)
}

// -- Classification and glossary (story 1257) ---------------------------------

export function getTaxonomy(): Promise<AxiosResponse<AkTaxonomyTerm[]>> {
  const request: AxiosRequestConfig = { method: 'GET', url: 'cms/ak/taxonomy' }
  return backendRequest(request)
}

export function getUrnCodes(
  pageType: AkUrnPageType
): Promise<AxiosResponse<AkUrnCode[]>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: 'cms/ak/urn-codes',
    params: { page_type: pageType },
  }
  return backendRequest(request)
}

export function getClassification(
  pageId: number
): Promise<AxiosResponse<AkPageClassification>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ak/pages/${pageId}/classification`,
  }
  return backendRequest(request)
}

/** Replace the page's whole term set -- live immediately, not revisioned. */
export function updateTerms(
  pageId: number,
  termIds: number[]
): Promise<AxiosResponse<AkPageClassification>> {
  const request: AxiosRequestConfig = {
    method: 'PUT',
    url: `cms/ak/pages/${pageId}/terms`,
    data: { term_ids: termIds },
  }
  return backendRequest(request)
}

export function updateRelations(
  pageId: number,
  relationType: AkTableItemType,
  toPageIds: number[]
): Promise<AxiosResponse<AkPageClassification>> {
  const request: AxiosRequestConfig = {
    method: 'PUT',
    url: `cms/ak/pages/${pageId}/relations`,
    data: { relation_type: relationType, to_page_ids: toPageIds },
  }
  return backendRequest(request)
}

export function getGlossaryTerms(): Promise<AxiosResponse<AkGlossaryTerm[]>> {
  const request: AxiosRequestConfig = { method: 'GET', url: 'cms/ak/glossary' }
  return backendRequest(request)
}

/** Rejects with 409 when the term already exists. */
export function createGlossaryTerm(
  term: AkGlossaryTermIn
): Promise<AxiosResponse<AkGlossaryTerm>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: 'cms/ak/glossary',
    data: term,
  }
  return backendRequest(request)
}

export function updateGlossaryTerm(
  termId: number,
  term: AkGlossaryTermIn
): Promise<AxiosResponse<AkGlossaryTerm>> {
  const request: AxiosRequestConfig = {
    method: 'PUT',
    url: `cms/ak/glossary/${termId}`,
    data: term,
  }
  return backendRequest(request)
}

export function deleteGlossaryTerm(
  termId: number
): Promise<AxiosResponse<void>> {
  const request: AxiosRequestConfig = {
    method: 'DELETE',
    url: `cms/ak/glossary/${termId}`,
  }
  return backendRequest(request)
}

/** The published rows a list block shows, same query as the public table. */
export function getTableRows(params: {
  page_type: AkTableItemType
  taxonomy_type?: string
  taxonomy_value?: string
  relation_target_path?: string
}): Promise<AxiosResponse<AkTableRow[]>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: 'cms/ak/table-rows',
    params,
  }
  return backendRequest(request)
}

/** The rows a related block shows: this page's own outgoing relations. */
export function getRelatedRows(
  pageId: number,
  relationType: AkTableItemType
): Promise<AxiosResponse<AkTableRow[]>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ak/pages/${pageId}/related`,
    params: { relation_type: relationType },
  }
  return backendRequest(request)
}

/** Every list table on a published page, with the rule that fills it. */
export function getTables(): Promise<AxiosResponse<AkTableLocation[]>> {
  const request: AxiosRequestConfig = { method: 'GET', url: 'cms/ak/tables' }
  return backendRequest(request)
}

export function getTypeChangePreview(
  pageId: number,
  pageType: AkChangeablePageType,
  urn?: string
): Promise<AxiosResponse<AkPageTypeChangePreview>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ak/pages/${pageId}/type-change-preview`,
    params: { page_type: pageType, ...(urn !== undefined && { urn }) },
  }
  return backendRequest(request)
}

/** Live immediately: the page leaves and joins tables at once. */
export function changePageType(
  pageId: number,
  pageType: AkChangeablePageType
): Promise<AxiosResponse<AkPageTypeChangePreview>> {
  const request: AxiosRequestConfig = {
    method: 'PUT',
    url: `cms/ak/pages/${pageId}/type`,
    data: { page_type: pageType },
  }
  return backendRequest(request)
}
