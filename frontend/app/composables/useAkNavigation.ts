import algoritmekaderService from '@/services/algoritmekader'
import type { AkPageTreeNode } from '@/services/algoritmekader'

// Shared across the whole AK section (sidebar tree + breadcrumb both read
// this) so the navigation list is fetched once, not once per component.
export const useAkNavigation = () => {
  const navigation = useState<AkPageTreeNode[]>('ak-navigation', () => [])

  const ensureLoaded = async () => {
    if (navigation.value.length === 0) {
      const { data } = await algoritmekaderService.getNavigation()
      navigation.value = (data.value || []).filter((item) => item.is_published)
    }
  }

  return {
    navigation,
    ensureLoaded,
  }
}

// The AK-relative path ("/index" for the section landing page), derived from
// the URL rather than from `route.params.path`: that param only exists on the
// [...path].vue catch-all, so a static sibling route under /algoritmekader
// read it as empty and every consumer concluded it was on the landing page.
export const useAkPath = () => {
  const route = useRoute()
  return computed(() => {
    const start = route.path.indexOf('/algoritmekader')
    if (start === -1) return '/index'
    return (
      route.path.slice(start + '/algoritmekader'.length).replace(/\/$/, '') ||
      '/index'
    )
  })
}
