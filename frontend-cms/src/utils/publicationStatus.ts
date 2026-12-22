export type StatusVariant = 'live' | 'draft' | 'offline'

export interface PublicationStatus {
  variant: StatusVariant
  label: string
}

/**
 * One wording for publication state across the CMS (AK pages, AR fields,
 * tiles). "Published with a newer draft" is still live for visitors, but the
 * editor's attention belongs on the pending change, hence the draft colour.
 */
export function publicationStatus(
  isPublished: boolean,
  hasUnpublishedChanges: boolean
): PublicationStatus {
  if (!isPublished) return { variant: 'offline', label: 'Niet gepubliceerd' }
  if (hasUnpublishedChanges) {
    return { variant: 'draft', label: 'Wijziging niet live' }
  }
  return { variant: 'live', label: 'Live' }
}
