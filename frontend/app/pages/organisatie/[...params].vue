<template>
  <div class="page">
    <div class="container row container--centered">
      <h1>{{ organisation.name }}</h1>
      <template v-if="organisation.show_page">
        <div class="about-section">
          <h2>{{ t('orgPage.aboutHeader') }}</h2>
          <div
            v-if="organisation.about"
            v-internal-links
            class="margin-bottom-0"
            v-html="organisation.about"
          />
          <p v-else>
            {{ t('orgPage.noAbout') }}
          </p>
          <div v-if="organisation.contact_info" class="contact-section">
            <b> {{ t('orgPage.contactInfo') }}&nbsp;</b>
            <ParseUrl>
              <div
                v-if="organisation.contact_info"
                v-internal-links
                v-html="organisation.contact_info"
              ></div>
            </ParseUrl>
          </div>
        </div>
        <h2 v-if="!!organisation.algoritme_versions.length">
          {{ t('orgPage.algorithmDescriptions') }}
        </h2>
      </template>
      <template v-else>
        <p>{{ t('orgPage.alternativeAlgorithmDescriptions') }}:</p>
      </template>
      <div
        v-if="organisation.algoritme_versions.length"
        class="result--list result--list__data"
      >
        <ul>
          <li
            v-for="(algoritme, index) in organisation.algoritme_versions"
            :key="algoritme.algoritme_id"
          >
            <GenericResultCard
              :set-focus="index == 0 && newFocusIsRequested"
              :algoritme="algoritme"
              @focus-has-been-set="newFocusIsRequested = false"
            >
            </GenericResultCard>
          </li>
        </ul>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import ParseUrl from '@/components/ParseUrl.vue'
import organisationService from '@/services/organisation'
import type {
  OrganisationPage,
  OrganisationRelationResponse,
} from '@/types/organisation'
import { organisatiePath } from '@/utils/canonical-path'

const { t } = useI18n()
const route = useRoute()
const params = route.params.params || []
const orgId = params.length === 1 ? params[0] : params.at(-2) || ''
if (!orgId) {
  throw createError({ statusCode: 404, message: 'Organisation ID not found' })
}
const { setOrganisation } = useOrganisation()
const newFocusIsRequested = ref<boolean>(false)

onMounted(() => {
  newFocusIsRequested.value = true
})

const { data } = await organisationService.getOne(orgId, Language.NLD)

const organisation = ref(data.value as OrganisationPage)
if (!organisation.value) {
  throw createError({
    statusCode: 404,
    fatal: true,
  })
}
setOrganisation(organisation.value)

const { p } = useTextLoader()
const description = computed(() =>
  p('Organisatie-details.meta-description', {
    'org-name': organisation.value.name,
    'algorithm-description-count':
      organisation.value.algoritme_versions.length.toString(),
  })
)
useSeoMeta({
  description: description.value,
  ogDescription: description.value,
})

// Same duplicate-URL exposure as the algorithm page. The middleware has already
// resolved `orgHierarchy`, so naming the canonical costs no extra request.
const orgHierarchy = useState<OrganisationRelationResponse | null>(
  'orgHierarchy',
  () => null
)
const canonicalUrl = computed(
  () =>
    `${useSiteConfig().url}/nl` +
    organisatiePath({
      org_id: orgId,
      code: organisation.value.algoritme_versions[0]?.code,
      name: organisation.value.name,
      hierarchy_path: orgHierarchy.value?.hierarchy_path,
    })
)

useHead({
  title: organisation.value.name,
  link: [{ rel: 'canonical', href: canonicalUrl.value }],
})
providePageTitle({
  title: organisation.value.name,
  labelType: 'plain-text',
})
</script>

<style scoped lang="scss">
.about-section {
  margin-bottom: 3em;
}

.contact-section {
  display: inline-flex;
}

.page {
  margin-bottom: 3em;
}

.margin-bottom-0 :deep(p) {
  margin-bottom: 0em;
}
</style>
