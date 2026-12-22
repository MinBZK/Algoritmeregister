import { describe, it, expect, beforeEach } from 'vitest'

import { useArEditorStore } from './ar-editor'

describe('useArEditorStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('starts clean', () => {
    const editor = useArEditorStore()
    expect(editor.unsavedChanges).toBe(false)
  })

  it('markDirty sets unsavedChanges to true', () => {
    const editor = useArEditorStore()
    editor.markDirty()
    expect(editor.unsavedChanges).toBe(true)
  })

  it('markClean resets unsavedChanges to false', () => {
    const editor = useArEditorStore()
    editor.markDirty()
    editor.markClean()
    expect(editor.unsavedChanges).toBe(false)
  })
})
