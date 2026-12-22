import { FastApiResponse } from '@/types/index'

export type OpenApiSchema =
  | ObjectSchema
  | StringSchema
  | EnumReferenceSchema
  | ArraySchema
  | ArrayOptionalSchema
  | BooleanSchema
  | EnumSchema

export interface AlgorithmInSchema {
  title: string
  required: string[]
  type: 'object'
  properties: {
    [key: string]:
      | ObjectSchema
      | StringSchema
      | EnumReferenceSchema
      | ArraySchema
      | ArrayOptionalSchema
  }
}

export interface BaseOpenApiSchema {
  title: string
  example: string | string[]
  show_always: boolean
  help_text: string
  instructions: string
  spellcheck?: boolean
  field_type?: string
  score_weight?: number
}

export interface ObjectSchema extends BaseOpenApiSchema {
  field_type?: never
  type: 'object'
  required?: string[]
  properties: {
    [key: string]: OpenApiSchema
  }
}

export interface StringSchema extends BaseOpenApiSchema {
  field_type: 'string'
  type: 'string'
  max_length_without_html: number
  allowed_html_tags?: string[]
}

export interface ArraySchema extends BaseOpenApiSchema {
  field_type: 'array'
  type: 'array'
  maxItems?: number
  anyOf: Array<{
    items: {
      $ref: string
    }
  }>
}

export interface ArrayOptionalSchema extends BaseOpenApiSchema {
  field_type: 'array'
  type: 'array'
  recommended_items: string[]
  anyOf: Array<{
    items: {
      $ref: string
    }
  }>
}

export interface EnumReferenceSchema extends BaseOpenApiSchema {
  field_type: 'enum'
  $ref: string
  anyOf: Array<{
    $ref: string
  }>
}

export interface BooleanSchema {
  type: 'boolean'
  title: string
}

export interface EnumSchema {
  type: 'string'
  title: string
  enum: string[]
  description: string
}

export interface MetaDataResponse extends FastApiResponse {
  data: {
    [key: string]: unknown
    components: {
      [key: string]: unknown
      schemas: {
        [key: string]: OpenApiSchema
      }
    }
  }
}
