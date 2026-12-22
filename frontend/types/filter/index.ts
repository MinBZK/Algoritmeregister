export interface FilterData {
  label: string
  key: string
  count: number
  children?: FilterData[]
  isOpen?: boolean
  has_children?: boolean
}

export interface QueryBase {
  page?: string
  limit?: string
  searchtext?: string
  sort_option?: string
}

export interface GenericQuery extends QueryBase {
  [key: string]: any
}

export interface GenericSelectedFilter {
  key: string
  value?: string
}

export enum SortableFilter {
  organisation = 'organisation',
  provider = 'provider',
}

export const SortOption = {
  sortByNumber: 'sort_number',
  sortByName: 'sort_name',
} as const
