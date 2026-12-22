import { AxiosRequestConfig } from 'axios'
import { backendRequest } from '.'
import { BrokenLinkResponse, BrokenLinkSource } from '@/types/brokenlink'

export async function getBrokenLinks(
  source: BrokenLinkSource = 'algoritmeregister'
): Promise<BrokenLinkResponse> {
  const request: AxiosRequestConfig = {
    method: 'GET',
    url: '/broken-links/NLD',
    params: { source },
  }
  return backendRequest(request)
}
