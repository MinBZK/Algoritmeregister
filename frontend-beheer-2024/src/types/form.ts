export interface ListWithLinks {
  title: string | null
  link: string | null
}

/**
 * Every shape a generated form field can hold. The form generator drives many
 * field types (textarea, rich text, single and multi select, list-with-links,
 * fixed), so a validation rule has to be able to receive any of them.
 */
export type FormFieldValue =
  | string
  | string[]
  | ListWithLinks[]
  | boolean
  | number
  | null
  | undefined

export type Rule = (value: FormFieldValue) => boolean | string

export interface FormFieldProperties {
  title: string
  maxLength?: number
  maxItems?: number
  type: string
  example?: string | string[]
  show_always: boolean
  help_text: string
  instructions: string
  rules?: Rule[]
  required: boolean
  allowedItems?: string[]
  recommendedItems?: string[]
  columnOneLabel?: string
  columnTwoLabel?: string
  fixedValue?: string
  placeholder?: string
  allowedHtmlTags?: string[]
  spellcheck?: boolean
}

export interface FormProperties {
  [key: string]: FormFieldProperties
}
