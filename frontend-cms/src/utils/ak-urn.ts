import type { AkPageCmsTreeNode } from '@/types/ak'

export type UrnPick = 'fill' | 'same' | 'confirm'

export const urnCode = (urn: string): string =>
  (urn.trim().split(':').pop() ?? '').split('-')[0] ?? ''

export const pickDecision = (current: string | null, code: string): UrnPick => {
  if (!current?.trim()) return 'fill'
  return urnCode(current) === code ? 'same' : 'confirm'
}

export const urnOwner = (
  urn: string,
  pages: AkPageCmsTreeNode[],
  ownPageId: number
): AkPageCmsTreeNode | undefined => {
  const typed = urn.trim()
  if (!typed) return undefined
  return pages.find((page) => page.urn === typed && page.id !== ownPageId)
}

export function isUrnConflict(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'status' in error &&
    error.status === 409 &&
    'data' in error &&
    String(error.data).startsWith('AK_URN_EXISTS')
  )
}
