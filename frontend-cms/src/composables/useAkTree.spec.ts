import { describe, it, expect } from 'vitest'
import { buildAkTree, ancestorIds, filterAkTree } from './useAkTree'
import type { AkPageCmsTreeNode } from '@/types/ak'

function node(
  id: number,
  parentId: number | null,
  position = 0,
  overrides: Partial<AkPageCmsTreeNode> = {}
): AkPageCmsTreeNode {
  return {
    id,
    parent_id: parentId,
    page_type: 'PAGE',
    slug: `slug-${id}`,
    path: `/slug-${id}`,
    position,
    depth: parentId === null ? 1 : 2,
    in_navigation: true,
    hide_path: false,
    title: `Titel ${id}`,
    summary: null,
    is_published: true,
    has_unpublished_changes: false,
    cms_owned: false,
    urn: null,
    last_edited_dt: null,
    published_dt: null,
    ...overrides,
  }
}

describe('buildAkTree', () => {
  it('nests children under their parent', () => {
    const tree = buildAkTree([node(1, null), node(2, 1), node(3, 1)])

    expect(tree).toHaveLength(1)
    expect(tree[0].children.map((c) => c.id)).toEqual([2, 3])
  })

  it('orders siblings by position, then id', () => {
    const tree = buildAkTree([
      node(1, null),
      node(2, 1, 5),
      node(3, 1, 1),
      node(4, 1, 1),
    ])

    expect(tree[0].children.map((c) => c.id)).toEqual([3, 4, 2])
  })

  it('keeps a node whose parent is missing as a root instead of dropping it', () => {
    // Losing a page silently in a CMS is worse than showing it in the wrong place.
    const tree = buildAkTree([node(2, 99)])

    expect(tree.map((n) => n.id)).toEqual([2])
  })

  it('handles an empty list', () => {
    expect(buildAkTree([])).toEqual([])
  })
})

describe('ancestorIds', () => {
  const nodes = [node(1, null), node(2, 1), node(3, 2)]

  it('returns every ancestor of the active page', () => {
    expect([...ancestorIds(nodes, 3)].sort((a, b) => a - b)).toEqual([1, 2])
  })

  it('returns nothing for a root page', () => {
    expect([...ancestorIds(nodes, 1)]).toEqual([])
  })

  it('returns nothing when no page is active', () => {
    expect([...ancestorIds(nodes, null)]).toEqual([])
  })

  it('stops on a cycle rather than hanging', () => {
    const cyclic = [node(1, 2), node(2, 1)]

    expect(() => ancestorIds(cyclic, 1)).not.toThrow()
    expect([...ancestorIds(cyclic, 1)].sort((a, b) => a - b)).toEqual([1, 2])
  })
})

describe('filterAkTree', () => {
  const tree = () =>
    buildAkTree([
      node(1, null, 0, { title: 'Onderwerpen', path: '/onderwerpen' }),
      node(2, 1, 0, {
        title: 'Transparantie',
        path: '/onderwerpen/transparantie',
      }),
      node(3, 1, 1, { title: 'Bias', path: '/onderwerpen/bias' }),
      node(4, null, 1, { title: 'Rollen', path: '/rollen' }),
    ])

  it('returns the tree unchanged for an empty query', () => {
    const roots = tree()
    const result = filterAkTree(roots, '  ')
    expect(result.roots).toBe(roots)
    expect(result.expandIds.size).toBe(0)
  })

  it('keeps matches with their ancestors and opens those ancestors', () => {
    const result = filterAkTree(tree(), 'BIAS')
    expect(result.roots.map((n) => n.id)).toEqual([1])
    expect(result.roots[0].children.map((n) => n.id)).toEqual([3])
    expect([...result.expandIds]).toEqual([1])
  })

  it('matches on the path as well as the title', () => {
    const result = filterAkTree(tree(), '/rollen')
    expect(result.roots.map((n) => n.id)).toEqual([4])
  })
})
