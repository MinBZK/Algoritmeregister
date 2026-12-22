import type { AkAsset, AkAssetConstraints, AkDuplicateAsset } from '@/types/ak'

export const PDF_MIME_TYPE = 'application/pdf'

export function isDocument(asset: Pick<AkAsset, 'mime_type'>): boolean {
  return asset.mime_type === PDF_MIME_TYPE
}

export function isPdfFile(file: File): boolean {
  return file.type === PDF_MIME_TYPE || /\.pdf$/i.test(file.name)
}

/** Link text for a PDF: its title plus the format, so the link says what it opens. */
export function documentLinkText(asset: AkAsset): string {
  return `${asset.title || asset.filename} (PDF)`
}

export function markdownForAsset(asset: AkAsset): string {
  if (isDocument(asset)) return `[${documentLinkText(asset)}](${asset.url})`
  const alt = asset.is_decorative ? '' : (asset.alt_text ?? '')
  return `![${alt}](${asset.url})`
}

/** The existing PDF from a 409 "same file uploaded twice", or null. */
export function duplicateFrom(error: unknown): AkDuplicateAsset | null {
  if (typeof error !== 'object' || error === null) return null
  if (!('status' in error) || error.status !== 409) return null
  if (!('data' in error)) return null
  const data = error.data as Partial<AkDuplicateAsset> | null
  return data && typeof data.message === 'string' && data.existing_asset
    ? { message: data.message, existing_asset: data.existing_asset }
    : null
}

/** A readable message from a rejected backend request. */
export function requestErrorMessage(error: unknown): string {
  const duplicate = duplicateFrom(error)
  if (duplicate) return duplicate.message
  if (
    typeof error === 'object' &&
    error !== null &&
    'data' in error &&
    typeof error.data === 'string'
  ) {
    return error.data
  }
  return 'Er is iets misgegaan.'
}

/** "Deze pdf kan niet …:\n- reden\n- reden" from the backend, split for a list. */
export function splitProblems(message: string): {
  heading: string
  items: string[]
} {
  const [heading, ...rest] = message.split('\n')
  return {
    heading,
    items: rest
      .map((line) => line.replace(/^-\s*/, '').trim())
      .filter((line) => line.length > 0),
  }
}

export interface InsertionResult {
  text: string
  cursor: number
}

/**
 * Splice `insertion` into `text` at the caret, replacing any selection.
 *
 * Blank lines are added only where missing, so inserting mid-paragraph does
 * not produce an inline image and inserting into a blank area does not pile up
 * empty lines.
 */
export function insertAtCursor(
  text: string,
  insertion: string,
  selectionStart: number,
  selectionEnd: number
): InsertionResult {
  const start = clamp(selectionStart, 0, text.length)
  const end = clamp(Math.max(selectionEnd, start), 0, text.length)

  const before = text.slice(0, start)
  const after = text.slice(end)

  const needsLeadingBreak = before.length > 0 && !before.endsWith('\n\n')
  const needsTrailingBreak = after.length > 0 && !after.startsWith('\n\n')

  const prefix = blankLinePadding(needsLeadingBreak, before.endsWith('\n'))
  const suffix = blankLinePadding(needsTrailingBreak, after.startsWith('\n'))

  const snippet = `${prefix}${insertion}${suffix}`

  return { text: `${before}${snippet}${after}`, cursor: start + snippet.length }
}

export interface IndentResult {
  text: string
  selectionStart: number
  selectionEnd: number
}

const INDENT = '    '

/**
 * Indent or outdent every line the selection touches.
 *
 * Four spaces, not a tab: that is what puts content inside an `!!! example`
 * admonition, and it is what the AK source uses.
 */
export function indentSelection(
  text: string,
  selectionStart: number,
  selectionEnd: number,
  direction: 'in' | 'out' = 'in'
): IndentResult {
  const start = clamp(selectionStart, 0, text.length)
  const end = clamp(Math.max(selectionEnd, start), 0, text.length)

  const blockStart = text.lastIndexOf('\n', start - 1) + 1
  const nextNewline = text.indexOf('\n', end)
  const blockEnd = nextNewline === -1 ? text.length : nextNewline

  const sourceLines = text.slice(blockStart, blockEnd).split('\n')
  // Blank lines inside a *multi-line* selection are left alone, so no trailing
  // whitespace appears. A single blank line is indented: that is how an editor
  // starts indented content under an `!!! example`.
  const skipBlank = sourceLines.length > 1

  const deltas: number[] = []
  const lines = sourceLines.map((line) => {
    if (direction === 'in') {
      if (skipBlank && line.trim() === '') {
        deltas.push(0)
        return line
      }
      deltas.push(INDENT.length)
      return `${INDENT}${line}`
    }
    const removed = /^( {1,4}|\t)/.exec(line)?.[0] ?? ''
    deltas.push(-removed.length)
    return line.slice(removed.length)
  })

  const block = lines.join('\n')
  const newText = `${text.slice(0, blockStart)}${block}${text.slice(blockEnd)}`

  if (start === end) {
    const caret = clamp(
      start + deltas[0],
      blockStart,
      blockStart + block.length
    )
    return { text: newText, selectionStart: caret, selectionEnd: caret }
  }

  return {
    text: newText,
    selectionStart: blockStart,
    selectionEnd: blockStart + block.length,
  }
}

/**
 * Put `before`/`after` around the selection (bold, link). With nothing
 * selected, `placeholder` is inserted and selected, so the editor can type
 * straight over it.
 */
export function wrapSelection(
  text: string,
  selectionStart: number,
  selectionEnd: number,
  before: string,
  after: string,
  placeholder: string
): IndentResult {
  const start = clamp(selectionStart, 0, text.length)
  const end = clamp(Math.max(selectionEnd, start), 0, text.length)
  const inner = text.slice(start, end) || placeholder
  const newText = `${text.slice(0, start)}${before}${inner}${after}${text.slice(end)}`
  const innerStart = start + before.length
  return {
    text: newText,
    selectionStart: innerStart,
    selectionEnd: innerStart + inner.length,
  }
}

/**
 * Start every line the selection touches with `prefix` (heading, bullet),
 * or remove it again when every touched line already has it -- the toolbar
 * button then works as a toggle.
 */
export function prefixLines(
  text: string,
  selectionStart: number,
  selectionEnd: number,
  prefix: string
): IndentResult {
  const start = clamp(selectionStart, 0, text.length)
  const end = clamp(Math.max(selectionEnd, start), 0, text.length)

  const blockStart = text.lastIndexOf('\n', start - 1) + 1
  const nextNewline = text.indexOf('\n', end)
  const blockEnd = nextNewline === -1 ? text.length : nextNewline

  const sourceLines = text.slice(blockStart, blockEnd).split('\n')
  const removing = sourceLines.every((line) => line.startsWith(prefix))
  const lines = sourceLines.map((line) =>
    removing ? line.slice(prefix.length) : `${prefix}${line}`
  )
  const block = lines.join('\n')
  const newText = `${text.slice(0, blockStart)}${block}${text.slice(blockEnd)}`

  if (start === end) {
    const shift = removing ? -prefix.length : prefix.length
    const caret = clamp(start + shift, blockStart, blockStart + block.length)
    return { text: newText, selectionStart: caret, selectionEnd: caret }
  }
  return {
    text: newText,
    selectionStart: blockStart,
    selectionEnd: blockStart + block.length,
  }
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max)
}

// Padding needed to leave a blank line on one side of the insertion: nothing
// when the side is already separated, and only the one newline still missing
// when a single newline is already there.
function blankLinePadding(needed: boolean, endsWithNewline: boolean): string {
  if (!needed) return ''
  return endsWithNewline ? '\n' : '\n\n'
}

/**
 * Client-side pre-check. A convenience, not the gate -- the backend sniffs the
 * bytes regardless.
 */
export function validateFile(
  file: File,
  constraints: AkAssetConstraints | null
): string | null {
  if (file.size === 0) return 'Dit bestand is leeg.'

  if (constraints) {
    if (file.size > constraints.max_bytes) {
      return `Dit bestand is ${formatBytes(file.size)}; het maximum is ${formatBytes(
        constraints.max_bytes
      )}.`
    }
    // An empty file.type happens for real files; do not reject those.
    if (file.type && !constraints.allowed_mime_types.includes(file.type)) {
      return `Bestandstype ${file.type} wordt niet ondersteund. Toegestaan: ${constraints.allowed_mime_types.join(
        ', '
      )}.`
    }
  }

  return null
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} kB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export function formatDimensions(asset: AkAsset): string {
  if (isDocument(asset)) {
    const pages = asset.page_count ?? 0
    return pages === 1 ? '1 pagina' : `${pages} pagina's`
  }
  if (asset.width === null || asset.height === null) return 'onbekend formaat'
  return `${asset.width} × ${asset.height} px`
}

/** Why this asset is on the follow-up list, or null. */
export function attentionReason(asset: AkAsset): string | null {
  if (isDocument(asset)) return asset.title ? null : 'Titel ontbreekt'
  if (asset.is_decorative) return null
  if (asset.alt_text_needs_review) {
    return asset.alt_text
      ? `Alt-tekst "${asset.alt_text}" is niet bruikbaar als beschrijving`
      : 'Alt-tekst ontbreekt'
  }
  if (!asset.alt_text) return 'Alt-tekst ontbreekt'
  return null
}
