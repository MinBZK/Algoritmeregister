import type { Language } from './algoritme'

export interface BrokenLink {
  id: number
  name: string
  lars: string
  broken_links: [string, number | null][]
  language: Language
  create_dt: string
  organisation: string
  batch: number
}
