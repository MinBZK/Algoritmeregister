import { describe, it, expect } from 'vitest'
import {
  attentionReason,
  documentLinkText,
  duplicateFrom,
  formatBytes,
  formatDimensions,
  indentSelection,
  insertAtCursor,
  isDocument,
  isPdfFile,
  markdownForAsset,
  prefixLines,
  requestErrorMessage,
  splitProblems,
  validateFile,
  wrapSelection,
} from './useAkAssets'
import type { AkAsset, AkAssetConstraints } from '@/types/ak'

function asset(overrides: Partial<AkAsset> = {}): AkAsset {
  return {
    id: 1,
    storage_key: 'extern/github.com/x.png',
    original_path: 'https://github.com/user-attachments/assets/x',
    filename: 'x.png',
    mime_type: 'image/png',
    width: 800,
    height: 600,
    byte_size: 2048,
    alt_text: 'Een duidelijke beschrijving',
    is_decorative: false,
    alt_text_needs_review: false,
    source_url: null,
    uploaded_by: 'redacteur',
    create_dt: '2026-08-24T10:00:00Z',
    url: '/api/media/ak/extern/github.com/x.png',
    title: null,
    page_count: null,
    a11y_confirmed_by: null,
    content_sha256: null,
    replaced_dt: null,
    ...overrides,
  }
}

function pdf(overrides: Partial<AkAsset> = {}): AkAsset {
  return asset({
    storage_key: 'uploads/handreiking.pdf',
    original_path: 'uploads/handreiking.pdf',
    filename: 'handreiking.pdf',
    mime_type: 'application/pdf',
    width: null,
    height: null,
    alt_text: null,
    title: 'Handreiking Algoritmeregister',
    page_count: 24,
    a11y_confirmed_by: 'redacteur',
    url: '/api/media/uploads/handreiking.pdf',
    ...overrides,
  })
}

const constraints: AkAssetConstraints = {
  max_bytes: 10 * 1024 * 1024,
  allowed_mime_types: ['image/gif', 'image/jpeg', 'image/png', 'image/svg+xml'],
}

function file(name: string, size: number, type: string): File {
  const blob = new Blob([new Uint8Array(size)], { type })
  return new File([blob], name, { type })
}

describe('markdownForAsset', () => {
  it('uses the alt text', () => {
    expect(markdownForAsset(asset())).toBe(
      '![Een duidelijke beschrijving](/api/media/ak/extern/github.com/x.png)'
    )
  })

  it('emits an empty alt text for a decorative image', () => {
    // `![](...)` is how a screen reader is told to skip an image; inventing
    // text here would defeat the decorative flag.
    const markdown = markdownForAsset(
      asset({ is_decorative: true, alt_text: 'iets' })
    )

    expect(markdown).toBe('![](/api/media/ak/extern/github.com/x.png)')
  })

  it('emits an empty alt text when there is none', () => {
    expect(markdownForAsset(asset({ alt_text: null }))).toBe(
      '![](/api/media/ak/extern/github.com/x.png)'
    )
  })
})

describe('insertAtCursor', () => {
  it('inserts into empty text without adding blank lines', () => {
    const result = insertAtCursor('', '![a](u)', 0, 0)

    expect(result.text).toBe('![a](u)')
    expect(result.cursor).toBe('![a](u)'.length)
  })

  it('separates the snippet from surrounding prose with blank lines', () => {
    const result = insertAtCursor(
      'Eerste alinea.Tweede alinea.',
      '![a](u)',
      14,
      14
    )

    expect(result.text).toBe('Eerste alinea.\n\n![a](u)\n\nTweede alinea.')
  })

  it('does not pile up blank lines that are already there', () => {
    // Caret sits after two newlines and two more follow, so neither side
    // needs padding -- the four existing newlines are reused as the
    // separators rather than six ending up in the body.
    const result = insertAtCursor('Alinea.\n\n\n\nSlot.', '![a](u)', 9, 9)

    expect(result.text).toBe('Alinea.\n\n![a](u)\n\nSlot.')
  })

  it('completes a single newline into a blank line', () => {
    const result = insertAtCursor('Alinea.\n', '![a](u)', 8, 8)

    expect(result.text).toBe('Alinea.\n\n![a](u)')
  })

  it('appends without a trailing blank line at the end of the text', () => {
    const result = insertAtCursor('Alinea.\n\n', '![a](u)', 9, 9)

    expect(result.text).toBe('Alinea.\n\n![a](u)')
  })

  it('replaces the selection', () => {
    const result = insertAtCursor('houd WEG houd', '![a](u)', 5, 8)

    expect(result.text).toContain('![a](u)')
    expect(result.text).not.toContain('WEG')
  })

  it('puts the caret after the inserted snippet', () => {
    const result = insertAtCursor('Alinea.', '![a](u)', 7, 7)

    expect(result.text.slice(0, result.cursor)).toBe(result.text)
  })

  it('clamps an out-of-range caret instead of corrupting the text', () => {
    // A stale selectionStart (the textarea was re-rendered) must not silently
    // truncate the body.
    const result = insertAtCursor('kort', '![a](u)', 999, 999)

    expect(result.text.startsWith('kort')).toBe(true)
    expect(result.text).toContain('![a](u)')
  })

  it('handles a reversed selection', () => {
    const result = insertAtCursor('abcdef', '![a](u)', 4, 2)

    expect(result.text).toContain('![a](u)')
    expect(result.text.startsWith('abcd')).toBe(true)
  })
})

describe('validateFile', () => {
  it('accepts a normal png', () => {
    expect(
      validateFile(file('x.png', 1024, 'image/png'), constraints)
    ).toBeNull()
  })

  it('rejects an empty file', () => {
    expect(validateFile(file('x.png', 0, 'image/png'), constraints)).toMatch(
      /leeg/
    )
  })

  it('rejects a file over the limit and names both sizes', () => {
    const message = validateFile(
      file('x.png', 11 * 1024 * 1024, 'image/png'),
      constraints
    )

    expect(message).toMatch(/11\.0 MB/)
    expect(message).toMatch(/10\.0 MB/)
  })

  it('rejects a disallowed type', () => {
    expect(
      validateFile(
        file('x.pptx', 1024, 'application/vnd.ms-powerpoint'),
        constraints
      )
    ).toMatch(/niet ondersteund/)
  })

  it('accepts a file whose type the browser could not determine', () => {
    // An empty file.type happens for real files; the backend sniffs the bytes,
    // so refusing here would block an upload that would have succeeded.
    expect(validateFile(file('x', 1024, ''), constraints)).toBeNull()
  })

  it('only checks emptiness when the constraints could not be fetched', () => {
    expect(
      validateFile(file('x.pptx', 1024, 'application/zip'), null)
    ).toBeNull()
    expect(validateFile(file('x.png', 0, 'image/png'), null)).toMatch(/leeg/)
  })
})

describe('attentionReason', () => {
  it('is null for a properly described image', () => {
    expect(attentionReason(asset())).toBeNull()
  })

  it('is null for a decorative image without alt text', () => {
    expect(
      attentionReason(asset({ is_decorative: true, alt_text: null }))
    ).toBeNull()
  })

  it('reports a missing alt text', () => {
    expect(attentionReason(asset({ alt_text: null }))).toBe(
      'Alt-tekst ontbreekt'
    )
  })

  it('quotes an unusable alt text so the editor sees what it says', () => {
    const reason = attentionReason(
      asset({ alt_text: 'image', alt_text_needs_review: true })
    )

    expect(reason).toContain('"image"')
    expect(reason).toContain('niet bruikbaar')
  })

  it('reports a flagged asset with no alt text as missing, not unusable', () => {
    expect(
      attentionReason(asset({ alt_text: null, alt_text_needs_review: true }))
    ).toBe('Alt-tekst ontbreekt')
  })
})

describe('formatting helpers', () => {
  it.each([
    [512, '512 B'],
    [2048, '2 kB'],
    [10 * 1024 * 1024, '10.0 MB'],
  ])('formats %i bytes as %s', (bytes, expected) => {
    expect(formatBytes(bytes)).toBe(expected)
  })

  it('formats dimensions', () => {
    expect(formatDimensions(asset())).toBe('800 × 600 px')
  })

  it('says so when dimensions are unknown', () => {
    // An SVG often has no pixel size at all.
    expect(formatDimensions(asset({ width: null, height: null }))).toBe(
      'onbekend formaat'
    )
  })
})

describe('indentSelection', () => {
  it('indents the line the caret sits on and moves the caret with it', () => {
    const result = indentSelection('regel', 2, 2, 'in')

    expect(result.text).toBe('    regel')
    expect(result.selectionStart).toBe(6)
    expect(result.selectionEnd).toBe(6)
  })

  it('indents every line a selection touches, even partially', () => {
    const result = indentSelection('een\ntwee\ndrie', 2, 6, 'in')

    expect(result.text).toBe('    een\n    twee\ndrie')
  })

  it('selects the whole indented block so a second click keeps working', () => {
    const result = indentSelection('een\ntwee', 1, 5, 'in')

    expect(result.selectionStart).toBe(0)
    expect(result.text.slice(result.selectionStart, result.selectionEnd)).toBe(
      '    een\n    twee'
    )
  })

  it('indents a blank line the caret sits on, to open an admonition body', () => {
    const result = indentSelection('!!! example\n', 12, 12, 'in')

    expect(result.text).toBe('!!! example\n    ')
    expect(result.selectionStart).toBe(16)
  })

  it('indents a single blank line even without a caret offset', () => {
    const result = indentSelection('', 0, 0, 'in')

    expect(result.text).toBe('    ')
  })

  it('leaves blank lines alone in a multi-line selection', () => {
    const result = indentSelection('een\n\ntwee', 0, 9, 'in')

    expect(result.text).toBe('    een\n\n    twee')
  })

  it('outdents four spaces', () => {
    const result = indentSelection('    een\n    twee', 0, 16, 'out')

    expect(result.text).toBe('een\ntwee')
  })

  it('outdents a partial indent without eating content', () => {
    const result = indentSelection('  een', 0, 5, 'out')

    expect(result.text).toBe('een')
  })

  it('outdents a literal tab, which the AK source also uses', () => {
    const result = indentSelection('\teen', 0, 4, 'out')

    expect(result.text).toBe('een')
  })

  it('is a no-op when there is nothing left to outdent', () => {
    const result = indentSelection('een', 0, 3, 'out')

    expect(result.text).toBe('een')
  })

  it('keeps the caret inside its line when outdenting from column 0', () => {
    const result = indentSelection('    een', 0, 0, 'out')

    expect(result.text).toBe('een')
    expect(result.selectionStart).toBe(0)
  })

  it('indents inside an admonition, which is what four spaces are for', () => {
    const result = indentSelection('!!! example\nInhoud', 12, 18, 'in')

    expect(result.text).toBe('!!! example\n    Inhoud')
  })
})

describe('wrapSelection', () => {
  it('wraps the selected text and keeps it selected', () => {
    const result = wrapSelection('een woord hier', 4, 9, '**', '**', 'vet')
    expect(result.text).toBe('een **woord** hier')
    expect(result.text.slice(result.selectionStart, result.selectionEnd)).toBe(
      'woord'
    )
  })

  it('inserts and selects the placeholder when nothing is selected', () => {
    const result = wrapSelection('ab', 1, 1, '[', '](https://)', 'linktekst')
    expect(result.text).toBe('a[linktekst](https://)b')
    expect(result.text.slice(result.selectionStart, result.selectionEnd)).toBe(
      'linktekst'
    )
  })
})

describe('prefixLines', () => {
  it('prefixes every touched line', () => {
    const result = prefixLines('een\ntwee\ndrie', 0, 6, '* ')
    expect(result.text).toBe('* een\n* twee\ndrie')
  })

  it('removes the prefix when every touched line already has it', () => {
    const result = prefixLines('## Kop\ntekst', 3, 3, '## ')
    expect(result.text).toBe('Kop\ntekst')
    expect(result.selectionStart).toBe(0)
  })

  it('moves the caret along with the added prefix', () => {
    const result = prefixLines('Kop', 1, 1, '## ')
    expect(result.text).toBe('## Kop')
    expect(result.selectionStart).toBe(4)
  })
})

describe('PDF assets', () => {
  it('tells a PDF from an image by its MIME type', () => {
    expect(isDocument(pdf())).toBe(true)
    expect(isDocument(asset())).toBe(false)
  })

  it('recognises a PDF file by type or by extension', () => {
    expect(isPdfFile(file('a.bin', 10, 'application/pdf'))).toBe(true)
    expect(isPdfFile(file('Handreiking.PDF', 10, ''))).toBe(true)
    expect(isPdfFile(file('a.png', 10, 'image/png'))).toBe(false)
  })

  it('uses the title plus the format as link text', () => {
    expect(documentLinkText(pdf())).toBe('Handreiking Algoritmeregister (PDF)')
  })

  it('falls back to the file name when there is no title', () => {
    expect(documentLinkText(pdf({ title: null }))).toBe('handreiking.pdf (PDF)')
  })

  it('copies a PDF as a link, not as an image', () => {
    expect(markdownForAsset(pdf())).toBe(
      '[Handreiking Algoritmeregister (PDF)](/api/media/uploads/handreiking.pdf)'
    )
  })

  it('shows the page count instead of dimensions', () => {
    expect(formatDimensions(pdf())).toBe("24 pagina's")
    expect(formatDimensions(pdf({ page_count: 1 }))).toBe('1 pagina')
  })

  it('needs follow-up only when the title is missing, never for alt text', () => {
    expect(attentionReason(pdf())).toBeNull()
    expect(attentionReason(pdf({ title: null }))).toBe('Titel ontbreekt')
  })
})

describe('splitProblems', () => {
  it('splits the backend message into a heading and list items', () => {
    const message = [
      'Deze pdf kan niet worden geüpload:',
      '- De pdf heeft geen taal ingesteld.',
      '',
      '- De pdf is niet getagd.',
    ].join('\n')

    expect(splitProblems(message)).toEqual({
      heading: 'Deze pdf kan niet worden geüpload:',
      items: ['De pdf heeft geen taal ingesteld.', 'De pdf is niet getagd.'],
    })
  })

  it('keeps a single-line message as a heading without items', () => {
    expect(splitProblems('Bestand is geen pdf.')).toEqual({
      heading: 'Bestand is geen pdf.',
      items: [],
    })
  })
})

describe('duplicateFrom', () => {
  it('returns the existing PDF from a 409', () => {
    const existing = pdf()
    const error = {
      status: 409,
      data: {
        message: "Deze pdf staat er al als 'X'.",
        existing_asset: existing,
      },
    }

    expect(duplicateFrom(error)).toEqual({
      message: "Deze pdf staat er al als 'X'.",
      existing_asset: existing,
    })
  })

  it('ignores other errors', () => {
    expect(duplicateFrom({ status: 422, data: 'Bestand is leeg.' })).toBeNull()
    expect(
      duplicateFrom({ status: 409, data: 'AR_FIELD_KEY_TAKEN' })
    ).toBeNull()
    expect(duplicateFrom(new Error('netwerk'))).toBeNull()
    expect(duplicateFrom(null)).toBeNull()
  })
})

describe('requestErrorMessage', () => {
  it('uses the backend text', () => {
    expect(requestErrorMessage({ status: 422, data: 'Bestand is leeg.' })).toBe(
      'Bestand is leeg.'
    )
  })

  it('uses the duplicate message instead of [object Object]', () => {
    const error = {
      status: 409,
      data: { message: 'Deze pdf staat er al.', existing_asset: pdf() },
    }

    expect(requestErrorMessage(error)).toBe('Deze pdf staat er al.')
  })

  it('falls back when there is no readable text', () => {
    expect(requestErrorMessage({ status: 500, data: { x: 1 } })).toBe(
      'Er is iets misgegaan.'
    )
    expect(requestErrorMessage(undefined)).toBe('Er is iets misgegaan.')
  })
})
