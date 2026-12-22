// Mirrors backend/app/schemas/ar_content.py. Hand-written rather than
// generated, same reasoning as types/ak.ts.
//
// v1 is Dutch-only (see the internal design notes, "Scoping 4.4") --
// a field_id already identifies a single bewerkbare eenheid, so this mirrors
// AK's page-editing shape (one id, one editable resource) rather than a
// per-language nested structure.

export interface ArContentRevision {
  id: number
  field_id: number
  revision_number: number
  body: string
  edited_by: string | null
  create_dt: string
}

export interface ArContentRevisionSummary {
  id: number
  revision_number: number
  edited_by: string | null
  create_dt: string
  is_published: boolean
}

export interface ArContentFieldForEditing {
  id: number
  group_id: number
  group_key: string
  field_key: string
  language: string
  is_html: boolean
  latest_revision: ArContentRevision | null
  published_revision_id: number | null
  published_revision_number: number | null
}

export interface ArContentOverviewRow {
  field_id: number
  group_id: number
  group_key: string
  field_key: string
  is_published: boolean
  has_unpublished_changes: boolean
}

export interface ArContentRevisionSaveIn {
  body: string
  // The revision the editor started from. The backend rejects the save with
  // 409 if the stored latest has moved on -- see save_revision() in
  // backend/app/controllers/ar_content.py.
  base_revision_number: number
}

export interface ArContentGroupDB {
  id: number
  group_key: string
  description: string | null
}

export interface ArContentGroupCreateIn {
  group_key: string
  description?: string | null
}

export interface ArContentGroupUpdateIn {
  // group_key is deliberately absent -- not renameable, see
  // backend/app/schemas/ar_content.py's ArContentGroupUpdateIn docstring.
  description: string | null
}

export interface ArContentFieldCreateIn {
  field_key: string
  is_html: boolean
  body?: string
}
