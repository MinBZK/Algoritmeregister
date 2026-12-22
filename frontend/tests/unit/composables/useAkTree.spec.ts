import { describe, it, expect } from 'vitest'

import { buildAkTree } from '../../../app/composables/useAkTree'
import type { AkPageTreeNode } from '../../../services/algoritmekader'

const node = (overrides: Partial<AkPageTreeNode>): AkPageTreeNode => ({
  id: 0,
  parent_id: null,
  page_type: 'PAGE',
  slug: '',
  path: '',
  position: 0,
  depth: 1,
  in_navigation: true,
  hide_path: false,
  title: '',
  summary: null,
  is_published: true,
  ...overrides,
})

const flat: AkPageTreeNode[] = [
  node({ id: 1, parent_id: null, path: '/onderwerpen', title: 'Onderwerpen' }),
  node({
    id: 2,
    parent_id: 1,
    path: '/onderwerpen/data',
    title: 'Data',
    depth: 2,
  }),
  node({
    id: 3,
    parent_id: null,
    path: '/rollen',
    title: 'Rollen',
    position: 1,
  }),
]

describe('buildAkTree', () => {
  it('nests children under their parent by id', () => {
    const tree = buildAkTree(flat, '/onderwerpen/data')
    expect(tree).toHaveLength(2)
    expect(tree[0].children).toHaveLength(1)
    expect(tree[0].children[0].id).toBe(2)
    expect(tree[1].children).toHaveLength(0)
  })

  it('expands a node when the active page is inside it', () => {
    const tree = buildAkTree(flat, '/onderwerpen/data')
    expect(tree[0].isOpen).toBe(true) // ancestor of the active page
    expect(tree[1].isOpen).toBe(false) // unrelated section
  })

  it('does not expand a section whose path merely shares a text prefix', () => {
    // /onderwerpen is NOT a prefix-match for /onderwerpen-2/x (must respect
    // the "/" boundary, not a naive string startsWith).
    const withLookalike = [
      ...flat,
      node({
        id: 4,
        parent_id: null,
        path: '/onderwerpen-2',
        title: 'Lookalike',
      }),
    ]
    const tree = buildAkTree(withLookalike, '/onderwerpen-2/x')
    const onderwerpen = tree.find((n) => n.path === '/onderwerpen')!
    const lookalike = tree.find((n) => n.path === '/onderwerpen-2')!
    expect(onderwerpen.isOpen).toBe(false)
    expect(lookalike.isOpen).toBe(true)
  })

  it('marks the active page itself as open (relevant when it has children)', () => {
    const tree = buildAkTree(flat, '/onderwerpen')
    const onderwerpen = tree.find((n) => n.path === '/onderwerpen')!
    expect(onderwerpen.isOpen).toBe(true)
  })
})
