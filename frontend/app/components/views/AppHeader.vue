<template>
  <header class="header" @keydown.escape="closeMenu">
    <div class="header__start">
      <div class="container">
        <button
          ref="menuButton"
          type="button"
          class="hidden-desktop button button--icon-hamburger"
          data-handler="toggle-nav"
          aria-controls="nav"
          :aria-expanded="menuExpanded ? 'true' : 'false'"
          @click="toggleMenu"
        >
          Menu
        </button>
        <div class="logo">
          <NuxtLink :to="localePath(`/`)">
            <img
              src="../../assets/images/logo.svg"
              alt="Logo Overheid.nl, ga naar de startpagina"
            />
          </NuxtLink>
          <div class="logo__you-are-here">
            <p class="visually-hidden">U bent nu hier:</p>
            <p>{{ t(`logoCaption`) }}</p>
          </div>
        </div>
      </div>
    </div>
    <nav
      id="nav"
      ref="navRef"
      class="header__nav"
      :class="!menuExpanded && 'header__nav--closed'"
    >
      <div class="container header-content">
        <ul class="header__primary-nav list list--unstyled">
          <li
            v-for="item in navigationItems"
            :key="item.label"
            :class="{ active: isActiveRoute(item.highlightOnRoutes) }"
          >
            <NuxtLink
              :to="localePath({ name: item.routeName })"
              :aria-current="
                isActiveRoute(item.highlightOnRoutes) ? 'page' : false
              "
              class="focus-border"
              >{{ item.label }}</NuxtLink
            >
          </li>
          <li :class="{ active: isAkActiveRoute }">
            <!-- De database-gevoede Nuxt-integratie (brok 3.1-3.7) --
            hierboven staat de oude MkDocs-site nog naast elkaar tot die
            wordt uitgefaseerd (fase 5 in the internal design notes). -->
            <NuxtLink
              :to="localePath('/algoritmekader')"
              class="focus-border"
              :aria-current="isAkActiveRoute ? 'page' : false"
              >{{ t('navigation.algoritmekader') }}</NuxtLink
            >
          </li>
        </ul>
      </div>
    </nav>
  </header>
</template>

<script setup lang="ts">
const { t } = useI18n()

const localePath = useLocalePath()

const navigationItems = computed(() => [
  {
    label: t('navigation.home'),
    routeName: 'index',
    highlightOnRoutes: ['index', 'index___nl'],
  },
  {
    label: t('navigation.algorithmRegister'),
    routeName: 'algoritme',
    highlightOnRoutes: [
      'algoritme',
      'algoritme___nl',
      'algoritme-slug-lars___nl',
      'algoritme-params___nl',
    ],
  },
  {
    label: t('navigation.organisatie'),
    routeName: 'organisatie',
    highlightOnRoutes: [
      'organisatie',
      'organisatie___nl',
      'organisatie-orgCode___nl',
      'organisatie-orgCode-orgId___nl',
      'organisatie-params___nl',
    ],
  },
  {
    label: t('navigation.sjablonen'),
    routeName: 'sjablonen',
    highlightOnRoutes: ['sjablonen', 'sjablonen___nl', 'sjablonen-id___nl'],
  },
  {
    label: t('navigation.dashboard'),
    routeName: 'dashboard',
    highlightOnRoutes: ['dashboard', 'dashboard___nl'],
  },
])
const currentRoute = useRoute()

// Drives both the `.active` highlight and `aria-current="page"` so the visual
// and programmatic "current page" state stay in sync (incl. child/detail routes
// listed in highlightOnRoutes). aria-current is bound explicitly because
// NuxtLink otherwise stamps its own by path matching — see the pitfalls note.
const isActiveRoute = (highlightOnRoutes: string[]) =>
  highlightOnRoutes.includes(currentRoute.name as string)

// Same route-name substring check AppBreadcrumb.vue already uses to detect
// AK routes -- the catch-all page's generated route name always contains
// "algoritmekader" across all three locale suffixes.
const isAkActiveRoute = computed(() =>
  (currentRoute.name?.toString() ?? '').includes('algoritmekader')
)

// Start closed so SSR/hydration does not flash the menu open on mobile.
const menuExpanded = ref(false)

const menuButton = ref<HTMLButtonElement | null>(null)
const navRef = ref<HTMLElement | null>(null)

const toggleMenu = () => {
  menuExpanded.value = !menuExpanded.value
}

// When the disclosure opens, move focus into the nav so keyboard users land
// on the first menu item instead of tabbing through the logo first.
watch(menuExpanded, async (open) => {
  if (!open) return
  await nextTick()
  navRef.value?.querySelector<HTMLElement>('a, button')?.focus()
})

// Escape closes the menu and returns focus to the toggle button.
const closeMenu = () => {
  if (!menuExpanded.value) return
  menuExpanded.value = false
  menuButton.value?.focus()
}

// set expanded to false after route change
watch(currentRoute, () => (menuExpanded.value = false))
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;

.active a {
  background-color: colors.$secondary;
  color: colors.$primary-darker !important;
}
a:focus {
  background-color: colors.$secondary;
  color: colors.$primary-dark;
}

.header-content {
  max-width: 1375px;
  padding: 0 1em;
  display: flex;
  justify-content: space-between;
}
</style>
