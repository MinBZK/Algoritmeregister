import type { RouteLocationRaw } from 'vue-router'
import type { IconName } from '@/components/ui/icons'

/**
 * The three things the CMS manages. The design replaces the old start screen
 * with a switcher between them, so the current one is always visible.
 */
export type Workspace = 'kader' | 'register' | 'media'

export interface WorkspaceDefinition {
  key: Workspace
  label: string
  icon: IconName
  to: RouteLocationRaw
}

export const WORKSPACES: WorkspaceDefinition[] = [
  {
    key: 'kader',
    label: "Algoritmekader-pagina's",
    icon: 'pages',
    to: { name: 'ak-pages' },
  },
  {
    key: 'register',
    label: "Algoritmeregister-pagina's",
    icon: 'database',
    to: { name: 'ar-content' },
  },
  { key: 'media', label: 'Media', icon: 'media', to: { name: 'media' } },
]

/**
 * Which workspace a route belongs to. Opening a page or field stays inside
 * its workspace, however deep; anything unknown falls back to the default.
 */
export function workspaceForRoute(
  name: string | symbol | null | undefined
): Workspace {
  const routeName = typeof name === 'string' ? name : ''
  if (routeName === 'media') return 'media'
  if (routeName.startsWith('ar-')) return 'register'
  return 'kader'
}

export function workspaceDefinition(key: Workspace): WorkspaceDefinition {
  return WORKSPACES.find((workspace) => workspace.key === key) ?? WORKSPACES[0]
}
