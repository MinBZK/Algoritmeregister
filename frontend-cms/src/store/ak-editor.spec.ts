import { describe, it, expect, beforeEach } from 'vitest'

import { useAkEditorStore } from './ak-editor'

describe('useAkEditorStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('starts clean', () => {
    const editor = useAkEditorStore()
    expect(editor.unsavedChanges).toBe(false)
  })

  it('markDirty sets unsavedChanges to true', () => {
    const editor = useAkEditorStore()
    editor.markDirty()
    expect(editor.unsavedChanges).toBe(true)
  })

  it('markClean resets unsavedChanges to false', () => {
    const editor = useAkEditorStore()
    editor.markDirty()
    editor.markClean()
    expect(editor.unsavedChanges).toBe(false)
  })
})
