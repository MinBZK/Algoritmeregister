// Composables
// Factory functions (createRouter, createWebHistory) are NOT auto-imported --
// unplugin-auto-import's 'vue-router' preset only covers composables. Keep
// this explicit, same as frontend-beheer-2024.
import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/store/auth'

const routes = [
  {
    path: '/',
    name: 'home',
    redirect: { name: 'ak-pages' },
  },
  {
    path: '/ak',
    name: 'ak-pages',
    component: () => import('@/views/AkPageTree.vue'),
    meta: { title: "Algoritmekader-pagina's", roles: ['content_editor'] },
  },
  {
    path: '/ak/:pageId',
    name: 'ak-page-edit',
    component: () => import('@/views/AkPageEdit.vue'),
    meta: { title: 'Pagina bewerken', roles: ['content_editor'] },
  },
  {
    path: '/ak-woordenlijst',
    name: 'ak-glossary',
    component: () => import('@/views/AkGlossary.vue'),
    meta: { title: 'Woordenlijst', roles: ['content_editor'] },
  },
  {
    path: '/ar',
    name: 'ar-content',
    component: () => import('@/views/ArContentList.vue'),
    meta: { title: 'AR-teksten', roles: ['content_editor'] },
  },
  {
    path: '/ar/:fieldId',
    name: 'ar-field-edit',
    component: () => import('@/views/ArContentEdit.vue'),
    meta: { title: 'Tekst bewerken', roles: ['content_editor'] },
  },
  {
    path: '/media',
    name: 'media',
    component: () => import('@/views/MediaLibrary.vue'),
    meta: { title: 'Media', roles: ['content_editor'] },
  },
  {
    path: '/geen-toegang',
    name: 'access-denied',
    component: () => import('@/views/AccessDenied.vue'),
    meta: { title: 'Geen toegang' },
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

// Real client-side route guard, checking the roles claim already on the
// Keycloak token -- deliberately added here, unlike frontend-beheer-2024
// (which has none, see the internal design notes, D1's "bestaand gat
// om niet te herhalen"). The backend Authoriser on every route is the real,
// independent second gate -- this guard is about not even rendering a
// screen a user has no business seeing, not a substitute for it.
router.beforeEach((to) => {
  const requiredRoles = to.meta.roles as string[] | undefined
  if (!requiredRoles || requiredRoles.length === 0) return true

  const authStore = useAuthStore()
  const hasAccess = requiredRoles.every((role) =>
    authStore.roles.includes(role)
  )
  if (!hasAccess && to.name !== 'access-denied') {
    return { name: 'access-denied' }
  }
  return true
})

// Move focus to the h1 after each navigation so screen readers announce the
// new page; update document.title to match.
router.afterEach((to) => {
  const pageTitle = to.meta?.title as string | undefined
  document.title = pageTitle
    ? `${pageTitle} — Algoritmeregister CMS`
    : 'Algoritmeregister CMS'

  const h1 = document.querySelector('h1')
  if (h1) {
    h1.setAttribute('tabindex', '-1')
    h1.focus()
  }
})

export default router
