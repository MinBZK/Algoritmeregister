import type { RouteLocationNormalized } from 'vue-router'
import { normalizeURL } from 'ufo'
import { slugify, organisatiePath } from '@/utils/canonical-path'
import { Language } from '@/types/algoritme'
import type { Algoritme } from '@/types/algoritme'
import algoritmeService from '@/services/algoritme'
import organisationService from '@/services/organisation'
import type {
  OrganisationCodeResponse,
  OrganisationPage,
  OrganisationRelationResponse,
} from '@/types/organisation'
import { isOrgId } from '@/utils/org-id'

const locale = 'nl'

// Shared with the components that build links, so a link can match the path
// this middleware would redirect to and skip the redirect entirely.
const stringFormat = slugify

// Nuxt only restores its context after an `await` written directly inside the
// defineNuxtRouteMiddleware callback, not inside these helpers. On the server,
// any composable a helper calls after its first `await` (useState, useFetch in
// the services, navigateTo) then throws "called outside of a plugin ... or Vue
// setup function", and the page ends in an error. So: take every useState before
// the first await, and run later composables through `nuxtApp.runWithContext`.
type NuxtApp = ReturnType<typeof useNuxtApp>

const redirectByOrgId = async (
  nuxtApp: NuxtApp,
  fullPath: string,
  orgId: string
) => {
  const organisation = useState<OrganisationPage | null>(
    'organisatie',
    () => null
  )
  const orgHierarchy = useState<OrganisationRelationResponse | null>(
    'orgHierarchy',
    () => null
  )
  if (
    !organisation.value ||
    organisation.value.algoritme_versions[0]?.org_id !== orgId
  ) {
    const { data } = await organisationService.getOne(orgId, Language.NLD)
    organisation.value = data.value as OrganisationPage
  }

  const { data } = await nuxtApp.runWithContext(() =>
    organisationService.getOrgRelationById(orgId)
  )
  orgHierarchy.value = data.value as OrganisationRelationResponse

  // Shared with the link builders and the page's rel=canonical, so all three
  // agree on one URL per organisation by construction.
  const expectedPath =
    `/${locale}` +
    organisatiePath({
      org_id: orgId,
      code: organisation.value.algoritme_versions[0]?.code,
      name: organisation.value.name,
      hierarchy_path: orgHierarchy.value?.hierarchy_path,
    })
  if (normalizeURL(fullPath) === normalizeURL(expectedPath)) return
  return nuxtApp.runWithContext(() => navigateTo({ path: expectedPath }))
}

const redirectByOrgCode = async (
  nuxtApp: NuxtApp,
  fullPath: string,
  orgCode: string
) => {
  const organisationIdentifier = useState<OrganisationCodeResponse | null>(
    'organisatieIdentifier',
    () => null
  )
  organisationIdentifier.value =
    await organisationService.getOrgIdByCode(orgCode)
  if (
    organisationIdentifier.value?.code === orgCode &&
    organisationIdentifier.value.org_id
  ) {
    const newPath = `/${locale}/organisatie/${organisationIdentifier.value.org_id}/${organisationIdentifier.value.code}`
    if (normalizeURL(fullPath) === normalizeURL(newPath)) return
    return nuxtApp.runWithContext(() => navigateTo(newPath))
  }
}

const handleOrganisationRedirect = async (
  nuxtApp: NuxtApp,
  fullPath: string,
  params: string[]
) => {
  const orgCode = params.length > 1 ? params.at(-2)! : params[0]
  if (!orgCode) return
  if (isOrgId(orgCode)) {
    return redirectByOrgId(nuxtApp, fullPath, orgCode)
  }
  return redirectByOrgCode(nuxtApp, fullPath, orgCode)
}

const redirectSingleLarsParam = async (
  nuxtApp: NuxtApp,
  lars: string,
  to: RouteLocationNormalized
) => {
  const algoritme = useState<Algoritme | null>('algoritme', () => null)
  const orgHierarchy = useState<OrganisationRelationResponse | null>(
    'orgHierarchy',
    () => null
  )
  if (lars.includes('C')) return

  const { data: algoritmeData } = await algoritmeService.getOne(
    lars,
    Language.NLD
  )
  algoritme.value = algoritmeData.value as Algoritme
  if (!algoritme.value) return

  const algoName = stringFormat(algoritme.value.name)
  const org_id = algoritme.value.org_id
  const { data: orgData } = await nuxtApp.runWithContext(() =>
    organisationService.getOrgRelationById(org_id)
  )
  orgHierarchy.value = orgData.value as OrganisationRelationResponse

  const path = orgHierarchy.value?.hierarchy_path
    ? `/${locale}/algoritme/${orgHierarchy.value.hierarchy_path}/${org_id}/${lars}/${algoName}`
    : `/${locale}/algoritme/${org_id}/${lars}/${algoName}`
  // Query en hash gaan mee: een bronlink van de assistent draagt de passage erin.
  return nuxtApp.runWithContext(() =>
    navigateTo({ path, query: to.query, hash: to.hash })
  )
}

const refreshAlgoritmeIfStale = async (lars: string) => {
  const algoritme = useState<Algoritme | null>('algoritme', () => null)
  if (!algoritme.value || algoritme.value.lars !== lars) {
    const { data: algoritmeData } = await algoritmeService.getOne(
      lars,
      Language.NLD
    )
    algoritme.value = algoritmeData.value as Algoritme
  }
}

const handleAlgoritmeRedirect = async (
  nuxtApp: NuxtApp,
  params: string[],
  to: RouteLocationNormalized
) => {
  const lars = params.length > 1 ? params.at(-2)! : params[0]
  if (!lars) return
  if (params.length === 1) {
    return redirectSingleLarsParam(nuxtApp, lars, to)
  }
  return refreshAlgoritmeIfStale(lars)
}

export default defineNuxtRouteMiddleware(async (to) => {
  const nuxtApp = useNuxtApp()
  const params = (to.params.params as string[]) || []
  if (to.path.includes('/organisatie/')) {
    return handleOrganisationRedirect(nuxtApp, to.fullPath, params)
  }
  if (to.path.includes('/algoritme/')) {
    return handleAlgoritmeRedirect(nuxtApp, params, to)
  }
})
