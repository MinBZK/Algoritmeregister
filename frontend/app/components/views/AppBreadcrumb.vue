<template>
  <div v-if="breadcrumbs.length != 0 && !error" class="row row--page-opener">
    <div class="container">
      <div class="breadcrumb">
        <p>{{ t('you-are-here') }}:</p>
        <ol>
          <li v-for="crumb in breadcrumbsWithLinks" :key="crumb.routeName">
            <NuxtLink
              v-if="crumb.routeName !== null"
              :to="localePath(`/${crumb.routeName}`)"
              >{{ crumb.label }}</NuxtLink
            >
            <span v-if="crumb.routeName == null">{{ crumb.label }}</span>
          </li>
          <li v-if="pathTail">{{ pathTail.label }}</li>
        </ol>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { navigationItems } from '@/config/config'
import { useAkNavigation, useAkPath } from '@/composables/useAkNavigation'
import { pageTitleInfo } from '~~/utils'

const error = useError()
const localePath = useLocalePath()

const { algoritme } = useAlgoritme()
const { organisation } = useOrganisation()
const { navigation: akNavigation } = useAkNavigation()
const akPath = useAkPath()

const { t } = useI18n()
const currentRoute = useRoute()

const navigationItemsTranslated = computed(() =>
  navigationItems.map((item) => {
    return { ...item, label: t(item.localeName) }
  })
)

type Crumb = {
  label: string
  routeName: string
}

// providePageTitle() runs in the page's setup, which on SSR may not have
// resolved when this renders -- so the segment fallback has to be presentable
// on its own rather than leaking a raw slug into the server-rendered HTML.
const capitalise = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

// AK paths are nested (each segment is a real ancestor page), unlike the
// flat routes the reduce below assumes -- a separate branch so the existing
// algoritme/organisatie/default logic stays untouched.
const akBreadcrumbs = (): Crumb[] => {
  const segments =
    akPath.value === '/index' ? [] : akPath.value.split('/').filter(Boolean)
  const homeTitle = akNavigation.value.find((n) => n.path === '/index')?.title

  const crumbs: Crumb[] = [
    { label: 'Home', routeName: '' },
    { label: homeTitle || 'Algoritmekader', routeName: 'algoritmekader' },
  ]

  let cumulativePath = ''
  segments.forEach((segment, index) => {
    cumulativePath += `/${segment}`
    const node = akNavigation.value.find((n) => n.path === cumulativePath)
    const isCurrentPage = index === segments.length - 1

    // A static route under /algoritmekader is a real page
    // but has no navigation node, so without this it would lose its own crumb.
    // Ancestors are skipped as before -- an unlinked ancestor is a dead link.
    if (!node && !isCurrentPage) return

    crumbs.push({
      label: node?.title || pageTitleInfo.value.title || capitalise(segment),
      routeName: `algoritmekader/${segments.slice(0, index + 1).join('/')}`,
    })
  })

  return crumbs
}

const breadcrumbs = computed<Crumb[]>(() => {
  const routeName = currentRoute.name?.toString()

  if (routeName?.includes('algoritmekader')) {
    // The source site hides its breadcrumb on Rollen/Onderwerpen pages
    // (hide_path), but our register always has the full ancestor chain
    // available, so we deliberately show it everywhere -- an explicit
    // product decision to diverge from the source's authored behaviour.
    return akBreadcrumbs()
  }

  const crumbStrings: string[] = currentRoute.path.split('/')
  const crumbs: Crumb[] = crumbStrings.reduce(
    (acc: Crumb[], crumb: string): Crumb[] => {
      if (!crumb) return acc
      if (['nl', 'footer'].includes(crumb)) return acc

      let crumbLabel = ''

      const defaultName = navigationItemsTranslated.value.find(
        (item) => item.routeName === crumb
      )?.label
      if (defaultName) crumbLabel = defaultName
      else if (routeName?.includes('algoritme-slug-lars')) {
        // Algoritme detail page. Ignore the slug for the breadcrumb.
        // Checks if path part is a code (minus first character as it can be a C for previews)
        if (isNaN(parseInt(crumb.slice(1)))) return acc
        crumbLabel = algoritme.value?.name || ''
      } else if (routeName?.includes('organisatie-orgCode-orgId')) {
        // Organisation detail page
        crumbLabel = organisation.value?.name || ''
      } else return acc
      if (!acc.some((c) => c.label === crumbLabel)) {
        acc.push({ label: crumbLabel, routeName: crumb })
      }
      return acc
    },
    []
  )

  // Add Home to the start if there is any routing at all.
  if (crumbs.length > 0) crumbs.unshift({ label: 'Home', routeName: '' })
  return crumbs
})

const breadcrumbsWithLinks = computed(() => breadcrumbs.value.slice(0, -1))
const pathTail = computed(() => breadcrumbs.value.slice(-1)[0])
</script>

<style scoped lang="scss">
@use '/assets/styles/variables' as variables;

.container {
  width: variables.$page-width;
}
</style>
