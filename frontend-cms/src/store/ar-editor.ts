// Tracks whether the AR content editor has changes that are not saved yet.
// Own Pinia store id ('ar-editor'), not a reuse of useAkEditorStore -- AK and
// AR editors are separate screens, and sharing one store would mean an AR
// edit's dirty flag reads back as "ak-editor" and vice versa. See
// store/ak-editor.ts for the pattern this mirrors.
export const useArEditorStore = defineStore('ar-editor', () => {
  const unsavedChanges = ref(false)

  function markDirty() {
    unsavedChanges.value = true
  }

  function markClean() {
    unsavedChanges.value = false
  }

  return { unsavedChanges, markDirty, markClean }
})
