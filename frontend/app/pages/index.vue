<template>
  <div>
    <div>
      <h1 class="homepage-title">
        {{ t('homepageTitle') }}
      </h1>
    </div>
    <div :class="[isMobile ? 'card-margins-xs' : 'card-margins']">
      <SearchBar @do-search="doSearch" />
      <div class="rows">
        <div class="row">
          <div class="columns">
            <div class="column">
              <FrontpageHighlightedAlgorithms />
            </div>
            <div class="column">
              <FrontpageMapCarousel />
            </div>
          </div>
        </div>
        <div class="row">
          <FrontpageInfoBlock
            :html="p('Home.documents')"
            class="documents-block"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Language } from '@/types/algoritme'
import { useMobileBreakpoint } from '~~/composables/useMobile'
import organisationService from '@/services/organisation'
import { SortOption } from '@/types/filter'
const isMobile = useMobileBreakpoint().medium
const { t } = useI18n()
const { p } = useTextLoader()
const localePath = useLocalePath()

const doSearch = async (searchtext: string) => {
  const router = useRouter()
  let query
  if (searchtext) {
    const response = await organisationService.getFullNameOrganisation(
      searchtext,
      Language.NLD
    )
    const org = response?.organisations[0]
    query = {
      ...(org?.org_id
        ? {
            organisation: org.org_id,
            include_children: 'true',
            page: '1',
            sort_option: SortOption.sortByName,
          }
        : { searchtext, page: '1', sort_option: SortOption.sortByName }),
    }
  }
  router.push(
    localePath({
      name: 'algoritme',
      query: { ...query, sort_option: SortOption.sortByName },
    })
  )
}

useSeoMeta({
  description: p('Home.meta-description'),
  ogDescription: p('Home.meta-description'),
})

useHead({ title: () => p('Home.title-tag') })
providePageTitle({
  title: 'Home.title-tag',
  labelType: 'text-loader-index',
})
</script>

<style scoped lang="scss">
// Do not `@use 'main.scss'` here: nuxt.config's `css` array already loads it
// globally. Importing it again from a scoped block re-emits all of it under
// this page's data-v- attribute -- a 525 kB chunk inlined into every response.
@use '/assets/styles/colors' as colors;

.btn-dark {
  background-color: colors.$primary;
  color: white;
}

.card-margins {
  padding: 40px 80px 60px 80px;
}

.card-margins-xs {
  padding: 10px 10px 0px 10px;
}

.homepage-title {
  color: colors.$primary-darker;
  text-align: center;
  margin-bottom: 0px;
}

.column {
  margin-bottom: 1em;
}
.row {
  margin-bottom: 0;
}

:deep(.documents-block) {
  h2 {
    font-size: 1em;
    font-weight: 700;
    line-height: inherit;
    margin-bottom: 0.5em;
  }

  .block-info p {
    margin-bottom: 0.75em;
  }

  ul,
  ol {
    list-style-type: disc;
    margin: 0;
    padding-left: 1.25em;
  }

  li {
    margin-bottom: 0.25em;
  }
}
</style>
