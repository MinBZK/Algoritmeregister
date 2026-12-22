// @types/quill doesn't declare a root-level 'quill' module matching the
// runtime import shape -- same shim as frontend-beheer-2024/src/editor.d.ts.
// Only the 'quill' block is needed here: ArRichTextEditor.vue doesn't import
// quill/modules/keyboard (no per-field keybinding customisation, see
// ArRichTextEditor.vue's own comment) and there is no spellcheck dependency
// to shim in this CMS.
declare module 'quill' {
  import Quill from 'quill/core'

  export default Quill
}
