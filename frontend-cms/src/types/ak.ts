// Mirrors backend/app/schemas/ak_content.py. Hand-written rather than
// generated: frontend-cms has no openapi-typescript step (unlike
// frontend-beheer-2024's `generate:types`), and this is a small, stable surface.

export interface AkPageCmsTreeNode {
  id: number
  parent_id: number | null
  page_type: string
  slug: string
  path: string
  position: number
  depth: number
  in_navigation: boolean
  hide_path: boolean
  title: string | null
  summary: string | null
  is_published: boolean
  has_unpublished_changes: boolean
  cms_owned: boolean
  urn: string | null
  last_edited_dt: string | null
  published_dt: string | null
  child_type: string
}

export interface AkPageRevision {
  id: number
  page_id: number
  revision_number: number
  title: string
  summary: string | null
  toelichting: string | null
  body: string | null
  body_html: string | null
  edited_by: string | null
  edit_comment: string | null
  create_dt: string
}

export interface AkPageRevisionSummary {
  id: number
  revision_number: number
  title: string
  edited_by: string | null
  edit_comment: string | null
  create_dt: string
  is_published: boolean
}

export interface AkPageForEditing {
  id: number
  parent_id: number | null
  path: string
  slug: string
  page_type: string
  depth: number
  position: number
  urn: string | null
  in_navigation: boolean
  hide_navigation: boolean
  hide_toc: boolean
  hide_path: boolean
  allow_excel_export: boolean
  external_url: string | null
  cms_owned: boolean
  latest_revision: AkPageRevision | null
  published_revision_id: number | null
  published_revision_number: number | null
}

export interface AkRevisionSaveIn {
  title: string
  summary: string | null
  toelichting: string | null
  body: string | null
  edit_comment: string | null
  // The revision the editor started from. The backend rejects the save with 409
  // if the stored latest has moved on -- see save_revision() in
  // backend/app/controllers/ak_page.py.
  base_revision_number: number
}

export interface AkPageMetadataIn {
  slug: string
  position: number
  urn: string | null
  in_navigation: boolean
  hide_navigation: boolean
  hide_toc: boolean
  hide_path: boolean
  allow_excel_export: boolean
  external_url: string | null
  page_type?: AkChangeablePageType
}

/** A node of the tree the sidebar renders, built client-side from parent_id. */
export interface AkTreeNode extends AkPageCmsTreeNode {
  children: AkTreeNode[]
}

// -- Tree management (brok 4.5) ---------------------------------------------

export interface AkPageCreateIn {
  parent_id: number | null
  title: string
  // Optional: the backend generates one from the title when omitted.
  slug?: string | null
}

export interface AkPageMoveIn {
  parent_id: number | null
  // Index among the new siblings; null appends.
  position?: number | null
}

export interface AkPageMoveResult {
  page: {
    id: number
    path: string
    slug: string
    parent_id: number | null
    position: number
    depth: number
  }
  // Every path that changed got a redirect -- the whole subtree, not just the
  // page that moved. Shown to the editor so the blast radius is visible.
  redirects_written: number
}

export interface AkPageDeletePreview {
  page_id: number
  title: string | null
  path: string
  descendant_count: number
}

export interface AkPageUnpublishPreview {
  page_id: number
  title: string | null
  path: string
  published_descendant_count: number
}

/** PrimeVue Tree's node shape. `data` carries our own node through unchanged. */
export interface PrimeTreeNode {
  key: string
  label: string
  data: AkTreeNode
  children?: PrimeTreeNode[]
}

// -- Media library (brok 2.4 / D5) -------------------------------------------

/** One asset as `GET /cms/assets` returns it. Mirrors `schemas.AkAssetOut`. */
export interface AkAsset {
  id: number
  storage_key: string
  original_path: string
  filename: string
  mime_type: string
  width: number | null
  height: number | null
  byte_size: number
  alt_text: string | null
  is_decorative: boolean
  alt_text_needs_review: boolean
  source_url: string | null
  uploaded_by: string | null
  create_dt: string
  url: string
  title: string | null
  page_count: number | null
  a11y_confirmed_by: string | null
  content_sha256: string | null
  replaced_dt: string | null
}

/** `detail` of the 409 when the same PDF is uploaded twice. */
export interface AkDuplicateAsset {
  message: string
  existing_asset: AkAsset
}

/** What an editor may change after upload: alt text for an image, title for a PDF. */
export interface AkAssetUpdatable {
  alt_text: string | null
  is_decorative: boolean
  title?: string | null
}

/** One place that links to an asset, from `GET cms/assets/{id}/usage`. */
export interface AkAssetUsage {
  kind: 'ar' | 'ak'
  id: number
  label: string
  published: boolean
}

/** Upload limits, fetched so form and backend cannot drift. */
export interface AkAssetConstraints {
  max_bytes: number
  allowed_mime_types: string[]
}

// -- Classification (story 1257) ---------------------------------------------

export type AkTableItemType = 'VEREISTE' | 'MAATREGEL' | 'HULPMIDDEL'

export type AkUrnPageType = 'VEREISTE' | 'MAATREGEL'

export type AkChangeablePageType = 'PAGE' | AkTableItemType

/** Mirrors `schemas.AkTableLocation`: a list table and the rule that fills it. */
export interface AkTableLocation {
  page_id: number
  page_title: string
  page_path: string
  page_type: AkTableItemType
  scope_kind: 'none' | 'taxonomy' | 'relation'
  taxonomy_type: string | null
  taxonomy_value: string | null
  relation_target_path: string | null
}

export interface AkLinkedPage {
  page_id: number
  title: string
  page_type: string
}

/** Mirrors `schemas.AkPageTypeChangePreview`. */
export interface AkPageTypeChangePreview {
  page_id: number
  from_type: string
  to_type: string
  is_published: boolean
  removed_terms: AkTaxonomyTerm[]
  removed_relations: AkLinkedPage[]
  removed_incoming: AkLinkedPage[]
  kept_incoming: AkLinkedPage[]
  urn_cleared: string | null
  in_navigation_before: boolean
  in_navigation_after: boolean
  parent_title: string | null
  parent_child_type_before: string | null
  parent_child_type_after: string | null
}

/** Mirrors `schemas.AkUrnCodeOut`. */
export interface AkUrnCode {
  code: string
  label: string
  count: number
  next_urn: string
}

export interface AkTaxonomyTerm {
  id: number
  taxonomy_type: string
  slug: string
  label: string
  position: number
  page_id: number | null
}

/** Mirrors `schemas.AkPageClassification`. `relations` is keyed by page type. */
export interface AkPageClassification {
  page_id: number
  page_type: string
  urn: string | null
  wetgeving: string | null
  axes: string[]
  relation_types: AkTableItemType[]
  term_ids: number[]
  relations: Partial<Record<AkTableItemType, number[]>>
}

// -- Glossary (story 1257) -----------------------------------------------------

export interface AkGlossaryTerm {
  id: number
  term: string
  definition: string
}

export interface AkGlossaryTermIn {
  term: string
  definition: string
}

/** One row of a table block, as visitors see it. Mirrors `schemas.AkRelatedPageOut`. */
export interface AkTableRow {
  id: number
  path: string
  urn: string | null
  title: string
  page_type: AkTableItemType
  wetgeving: string | null
  rol: string[]
  levenscyclus: string[]
  onderwerp: string[]
}
