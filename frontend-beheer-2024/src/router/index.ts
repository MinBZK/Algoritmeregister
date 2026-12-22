// Composables
// Factory functions (createRouter, createWebHistory) are NOT auto-imported —
// unplugin-auto-import's 'vue-router' preset only covers composables
// (useRouter, useRoute, onBeforeRouteLeave, etc.). Keep this explicit.
import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'algorithm.index',
    component: () => import('@/views/Overview.vue'),
    meta: { title: 'Overzicht' },
  },
  {
    path: '/algoritme/aanmaken',
    name: 'algorithm.create',
    component: () => import('@/views/FormGenerator.vue'),
    meta: { title: 'Algoritme aanmaken' },
  },
  {
    path: '/algoritme/:lars/bewerken/:algVersionId?',
    name: 'algorithm.edit',
    component: () => import('@/views/FormGenerator.vue'),
    props: true,
    meta: { title: 'Algoritme bewerken' },
  },
  {
    path: '/organisatie',
    name: 'organisation.index',
    component: () => import('@/views/Organisation.vue'),
    meta: { title: 'Organisatie' },
  },
  {
    path: '/archief',
    name: 'archive.index',
    component: () => import('@/views/Archive.vue'),
    meta: { title: 'Archief' },
  },
  {
    path: '/dashboard',
    name: 'dashboard.index',
    component: () => import('@/views/Dashboard.vue'),
    meta: { title: 'Dashboard' },
  },
  {
    path: '/beheer',
    component: () => import('@/views/admin-page/AdminPage.vue'),
    redirect: '/beheer/user',
    children: [
      {
        path: 'user',
        name: 'beheer.user',
        component: () => import('@/views/admin-page/UserManagement.vue'),
        meta: { title: 'Gebruikersbeheer' },
      },
      {
        path: 'organisation',
        name: 'beheer.organisation',
        component: () => import('@/views/admin-page/org/OrgsOverview.vue'),
        meta: { title: 'Organisatiebeheer' },
      },
      {
        path: 'organisation/:orgCode',
        name: 'orgView',
        component: () => import('@/views/admin-page/org/OrgDetails.vue'),
        props: true,
        meta: { title: 'Organisatiedetails' },
      },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

// Move focus to the h1 after each navigation so screen readers announce the new page
// Update document.title so the browser tab and screen readers reflect the current page
router.afterEach((to) => {
  const pageTitle = to.meta?.title as string | undefined
  document.title = pageTitle
    ? `${pageTitle} — AR Selfserviceformulier`
    : 'AR Selfserviceformulier'

  const h1 = document.querySelector('h1')
  if (h1) {
    h1.setAttribute('tabindex', '-1')
    h1.focus()
  }
})

export default router
