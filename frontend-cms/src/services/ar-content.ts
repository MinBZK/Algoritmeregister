import { AxiosRequestConfig, AxiosResponse } from 'axios'
import { backendRequest } from '@/services'
import type {
  ArContentFieldCreateIn,
  ArContentFieldForEditing,
  ArContentGroupCreateIn,
  ArContentGroupDB,
  ArContentGroupUpdateIn,
  ArContentOverviewRow,
  ArContentRevision,
  ArContentRevisionSaveIn,
  ArContentRevisionSummary,
} from '@/types/ar-content'

// Backend routes live in backend/app/routers/cms.py, all behind
// Authoriser(AuthType.RoleOnly, role=Role.ContentEditor).

export function getOverview(): Promise<AxiosResponse<ArContentOverviewRow[]>> {
  const request: AxiosRequestConfig = { method: 'GET', url: 'cms/ar/content' }
  return backendRequest(request)
}

export function getField(
  fieldId: number
): Promise<AxiosResponse<ArContentFieldForEditing>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ar/content/${fieldId}`,
  }
  return backendRequest(request)
}

export function getRevisions(
  fieldId: number
): Promise<AxiosResponse<ArContentRevisionSummary[]>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ar/content/${fieldId}/revisions`,
  }
  return backendRequest(request)
}

/** Full content of one past revision -- getRevisions() leaves `body` out. */
export function getRevision(
  fieldId: number,
  revisionId: number
): Promise<AxiosResponse<ArContentRevision>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/ar/content/${fieldId}/revisions/${revisionId}`,
  }
  return backendRequest(request)
}

/** Save a draft. Rejects with status 409 when another editor saved first. */
export function saveRevision(
  fieldId: number,
  revision: ArContentRevisionSaveIn
): Promise<AxiosResponse<ArContentFieldForEditing>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: `cms/ar/content/${fieldId}/revisions`,
    data: revision,
  }
  return backendRequest(request)
}

/** Point the field at a revision -- immediately live. Also used to roll back. */
export function publishRevision(
  fieldId: number,
  revisionId: number
): Promise<AxiosResponse<ArContentFieldForEditing>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: `cms/ar/content/${fieldId}/publish`,
    data: { revision_id: revisionId },
  }
  return backendRequest(request)
}

// -- Groep- en veldbeheer (Stap 5b) -------------------------------------------

export function createGroup(
  group: ArContentGroupCreateIn
): Promise<AxiosResponse<ArContentGroupDB>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: 'cms/ar/content/groups',
    data: group,
  }
  return backendRequest(request)
}

export function updateGroup(
  groupId: number,
  group: ArContentGroupUpdateIn
): Promise<AxiosResponse<ArContentGroupDB>> {
  const request: AxiosRequestConfig = {
    method: 'PUT',
    url: `cms/ar/content/groups/${groupId}`,
    data: group,
  }
  return backendRequest(request)
}

/** Rejects with 409 if the group still has fields. */
export function deleteGroup(groupId: number): Promise<AxiosResponse<void>> {
  const request: AxiosRequestConfig = {
    method: 'DELETE',
    url: `cms/ar/content/groups/${groupId}`,
  }
  return backendRequest(request)
}

export function createField(
  groupId: number,
  field: ArContentFieldCreateIn
): Promise<AxiosResponse<ArContentFieldForEditing>> {
  const request: AxiosRequestConfig = {
    method: 'POST',
    url: `cms/ar/content/groups/${groupId}/fields`,
    data: field,
  }
  return backendRequest(request)
}

export function deleteField(fieldId: number): Promise<AxiosResponse<void>> {
  const request: AxiosRequestConfig = {
    method: 'DELETE',
    url: `cms/ar/content/fields/${fieldId}`,
  }
  return backendRequest(request)
}
