// Tracks whether the editor has changes that are not saved yet.
//
// Split out of the view so the route guard can ask about it without reaching
// into a component -- same shape as frontend-beheer-2024's store/form-data.ts,
// which its "unsaved changes" dialog in views/Organisation.vue reads.
export const useAkEditorStore = defineStore('ak-editor', () => {
  const unsavedChanges = ref(false)

  function markDirty() {
    unsavedChanges.value = true
  }

  function markClean() {
    unsavedChanges.value = false
  }

  return { unsavedChanges, markDirty, markClean }
})
