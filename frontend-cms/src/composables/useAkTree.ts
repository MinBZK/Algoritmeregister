import type { AkPageCmsTreeNode, AkTreeNode } from '@/types/ak'

/**
 * Rebuild the hierarchy from the flat list the backend returns.
 *
 * The API deliberately returns one flat, depth-ordered list rather than a
 * nested structure, so it stays a single query at any depth (see
 * `get_cms_tree` in backend/app/crud/ak_page.py). Assembling the tree is
 * therefore the client's job -- same split as the public site's own
 * `useAkTree.ts` in frontend/.
 *
 * Orphans (a node whose parent is missing from the list) are kept as roots
 * rather than dropped: losing a page silently in a CMS is worse than showing
 * it in the wrong place.
 */
export function buildAkTree(nodes: AkPageCmsTreeNode[]): AkTreeNode[] {
  const byId = new Map<number, AkTreeNode>()
  for (const node of nodes) {
    byId.set(node.id, { ...node, children: [] })
  }

  const roots: AkTreeNode[] = []
  for (const node of byId.values()) {
    const parent = node.parent_id === null ? null : byId.get(node.parent_id)
    if (parent) {
      parent.children.push(node)
    } else {
      roots.push(node)
    }
  }

  const sortByPosition = (list: AkTreeNode[]) => {
    list.sort((a, b) => a.position - b.position || a.id - b.id)
    list.forEach((child) => sortByPosition(child.children))
  }
  sortByPosition(roots)

  return roots
}

/** The ids from `pageId` up to its root, so the tree can open on the active page. */
export function ancestorIds(
  nodes: AkPageCmsTreeNode[],
  pageId: number | null
): Set<number> {
  const parentOf = new Map<number, number | null>(
    nodes.map((node) => [node.id, node.parent_id])
  )
  const ids = new Set<number>()

  let current = pageId === null ? undefined : parentOf.get(pageId)
  while (current !== undefined && current !== null) {
    if (ids.has(current)) break // defensive: a cycle would otherwise hang the UI
    ids.add(current)
    current = parentOf.get(current)
  }

  return ids
}

export interface FilteredAkTree {
  roots: AkTreeNode[]
  /** Every node that has a match somewhere below it, to open in the tree. */
  expandIds: Set<number>
}

/**
 * The part of the tree whose title or path contains `query` (case-insensitive),
 * with each match's ancestors kept so it stays findable in context. An empty
 * query returns the tree unchanged.
 */
export function filterAkTree(
  roots: AkTreeNode[],
  query: string
): FilteredAkTree {
  const needle = query.trim().toLowerCase()
  const expandIds = new Set<number>()
  if (!needle) return { roots, expandIds }

  const matches = (node: AkTreeNode) =>
    (node.title ?? node.slug).toLowerCase().includes(needle) ||
    node.path.toLowerCase().includes(needle)

  const prune = (list: AkTreeNode[]): AkTreeNode[] =>
    list.flatMap((node) => {
      const children = prune(node.children)
      if (children.length > 0) expandIds.add(node.id)
      if (children.length === 0 && !matches(node)) return []
      return [{ ...node, children }]
    })

  return { roots: prune(roots), expandIds }
}
