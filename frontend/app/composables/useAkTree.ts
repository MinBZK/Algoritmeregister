import type { AkPageTreeNode } from '@/services/algoritmekader'

export type AkTreeNode = AkPageTreeNode & {
  children: AkTreeNode[]
  isOpen: boolean
}

// A section (and its ancestors) starts expanded when the active page is
// inside it -- everything else starts collapsed. Pure function so it's easy
// to reason about/test independently of the component that renders it.
export const buildAkTree = (
  flat: AkPageTreeNode[],
  activePath: string
): AkTreeNode[] => {
  const byId = new Map<number, AkTreeNode>()
  flat.forEach((node) => {
    const isAncestorOrSelf =
      activePath === node.path || activePath.startsWith(`${node.path}/`)
    byId.set(node.id, { ...node, children: [], isOpen: isAncestorOrSelf })
  })

  const roots: AkTreeNode[] = []
  byId.forEach((node) => {
    const parent =
      node.parent_id !== null ? byId.get(node.parent_id) : undefined
    if (parent) {
      parent.children.push(node)
    } else {
      roots.push(node)
    }
  })

  return roots
}
