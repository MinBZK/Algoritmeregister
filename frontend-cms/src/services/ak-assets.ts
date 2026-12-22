import { AxiosRequestConfig, AxiosResponse } from 'axios'
import { backendRequest } from '@/services'
import type {
  AkAsset,
  AkAssetConstraints,
  AkAssetUpdatable,
  AkAssetUsage,
} from '@/types/ak'

// Backend routes live in backend/app/routers/cms.py, all behind
// Authoriser(AuthType.RoleOnly, role=Role.ContentEditor).

export function getAssets(
  needsAttention = false
): Promise<AxiosResponse<AkAsset[]>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: 'cms/assets',
    params: needsAttention ? { needs_attention: true } : undefined,
  }
  return backendRequest(request)
}

export function getAssetConstraints(): Promise<
  AxiosResponse<AkAssetConstraints>
> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: 'cms/assets/constraints',
  }
  return backendRequest(request)
}

/**
 * Upload one image as multipart.
 *
 * No explicit Content-Type header: the browser has to set it, because it is
 * the only party that knows the multipart boundary. Setting it by hand
 * produces a body the server cannot parse.
 */
export function uploadAsset(
  file: File,
  altText: string,
  isDecorative: boolean,
  document?: { title: string; a11yConfirmed: boolean }
): Promise<AxiosResponse<AkAsset>> {
  const body = new FormData()
  body.append('file', file)
  if (altText) body.append('alt_text', altText)
  body.append('is_decorative', String(isDecorative))
  if (document) {
    if (document.title) body.append('title', document.title)
    body.append('a11y_confirmed', String(document.a11yConfirmed))
  }

  const request: AxiosRequestConfig = {
    method: 'POST',
    url: 'cms/assets',
    data: body,
  }
  return backendRequest(request)
}

export function updateAsset(
  assetId: number,
  asset: AkAssetUpdatable
): Promise<AxiosResponse<AkAsset>> {
  const request: AxiosRequestConfig = {
    method: 'PUT',
    url: `cms/assets/${assetId}`,
    data: asset,
  }
  return backendRequest(request)
}

/** New version of a PDF under the same address; every link then opens it. */
export function replaceAssetFile(
  assetId: number,
  file: File,
  document: { title: string; a11yConfirmed: boolean }
): Promise<AxiosResponse<AkAsset>> {
  const body = new FormData()
  body.append('file', file)
  if (document.title) body.append('title', document.title)
  body.append('a11y_confirmed', String(document.a11yConfirmed))

  const request: AxiosRequestConfig = {
    method: 'PUT',
    url: `cms/assets/${assetId}/file`,
    data: body,
  }
  return backendRequest(request)
}

export function getAssetUsage(
  assetId: number
): Promise<AxiosResponse<AkAssetUsage[]>> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: `cms/assets/${assetId}/usage`,
  }
  return backendRequest(request)
}

export function deleteAsset(assetId: number): Promise<AxiosResponse<void>> {
  const request: AxiosRequestConfig = {
    method: 'DELETE',
    url: `cms/assets/${assetId}`,
  }
  return backendRequest(request)
}
