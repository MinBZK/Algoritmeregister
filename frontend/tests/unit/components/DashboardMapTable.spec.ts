import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'

import DashboardMapTable from '../../../app/components/dashboard/DashboardMapTable.vue'
import type { DocumentCount } from '../../../services/aggregates'

// Nuxt auto-imports these at the macro level; vitest needs them as globals.
vi.stubGlobal('computed', computed)
vi.stubGlobal('ref', ref)
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))
vi.stubGlobal('useLocalePath', () => (path: string) => path)

const makeRow = (overrides: Partial<DocumentCount> = {}): DocumentCount => ({
  name: 'Org',
  identifier: 'GM0001',
  number_of_algorithmdescriptions: 0,
  show_page: false,
  joined: false,
  code: 'c1',
  org_id: 'so0001',
  ...overrides,
})

// One collaboration spanning multiple member municipalities all share one `code`.
const taxData: DocumentCount[] = [
  makeRow({ name: 'Cocensus', identifier: 'GM0363', code: 'cocensus' }),
  makeRow({ name: 'Cocensus', identifier: 'GM0392', code: 'cocensus' }),
  makeRow({ name: 'Cocensus', identifier: 'GM0400', code: 'cocensus' }),
  makeRow({ name: 'BsGW', identifier: 'GM0888', code: 'bsgw' }),
  makeRow({ name: 'BsGW', identifier: 'GM0889', code: 'bsgw' }),
]

const mountTable = (props: Record<string, unknown>) =>
  mount(DashboardMapTable, {
    props,
    global: {
      stubs: {
        // Stub NuxtLink to a simple anchor so it resolves in the test env.
        NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
      },
    },
  })

describe('DashboardMapTable', () => {
  it('dedups rows by code when organisationType is taxCollaboration', () => {
    const wrapper = mountTable({
      data: taxData,
      organisationType: 'taxCollaboration',
    })

    // 5 member rows across 2 collaborations → 2 rendered rows
    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(2)

    const text = wrapper.text()
    expect(text).toContain('Cocensus')
    expect(text).toContain('BsGW')
  })

  it('passes data through unchanged for non-grouped organisation types', () => {
    const wrapper = mountTable({
      data: taxData,
      organisationType: 'municipality',
    })

    // No dedup → one row per member municipality
    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(5)
  })

  it('passes data through unchanged when organisationType is omitted', () => {
    const wrapper = mountTable({ data: taxData })

    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(5)
  })

  it('renders an empty table body for an empty dataset', () => {
    const wrapper = mountTable({
      data: [],
      organisationType: 'taxCollaboration',
    })

    expect(wrapper.findAll('tbody tr')).toHaveLength(0)
  })
})
