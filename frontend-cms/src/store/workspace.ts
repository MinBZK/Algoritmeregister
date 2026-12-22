import { getAssets } from '@/services/ak-assets'
import { getPages } from '@/services/ak-pages'
import { getOverview } from '@/services/ar-content'
import { attentionReason } from '@/composables/useAkAssets'
import type { Workspace } from '@/utils/workspaces'

export interface WorkspaceSummary {
  /** Number shown next to "Pagina's" in the sidebar. */
  count: number
  /** Line under the workspace name in the switcher menu. */
  meta: string
}

export function pagesSummary(count: number): WorkspaceSummary {
  return { count, meta: `${count} pagina's` }
}

export function fieldsSummary(count: number): WorkspaceSummary {
  return { count, meta: `${count} teksten` }
}

export function mediaSummary(
  total: number,
  needsAttention: number
): WorkspaceSummary {
  const images = total === 1 ? '1 afbeelding' : `${total} afbeeldingen`
  return {
    count: total,
    meta:
      needsAttention > 0
        ? `${images}, ${needsAttention} zonder bruikbare alt-tekst`
        : images,
  }
}

/**
 * Counts for the workspace switcher and sidebar. Each overview screen reports
 * its own numbers after it loads (so nothing is fetched twice); the switcher
 * only fetches what is still missing when its menu opens.
 */
export const useWorkspaceStore = defineStore('workspace', () => {
  const summaries = ref<Partial<Record<Workspace, WorkspaceSummary>>>({})

  function report(workspace: Workspace, summary: WorkspaceSummary) {
    summaries.value[workspace] = summary
  }

  async function loadMissing() {
    const loaders: Record<Workspace, () => Promise<WorkspaceSummary>> = {
      kader: async () => pagesSummary((await getPages()).data.length),
      register: async () => fieldsSummary((await getOverview()).data.length),
      media: async () => {
        const assets = (await getAssets()).data
        return mediaSummary(
          assets.length,
          assets.filter((asset) => attentionReason(asset) !== null).length
        )
      },
    }
    const missing = (Object.keys(loaders) as Workspace[]).filter(
      (key) => !summaries.value[key]
    )
    // A failed count only leaves its meta line empty; it is not worth an
    // error message on top of whatever the editor is doing.
    await Promise.allSettled(
      missing.map(async (key) => report(key, await loaders[key]()))
    )
  }

  return { summaries, report, loadMissing }
})
