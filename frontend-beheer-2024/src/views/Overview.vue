<template>
  <v-row class="mt-10">
    <v-col class="d-flex align-center">
      <div>
        <h1 id="overview-title" :class="{ 'text-h4 px-0': true }">
          Overzicht {{ authStore.selectedOrg?.name }}
        </h1>
        <span v-if="flowLabel" class="text-body-1 text-medium-emphasis">
          {{ flowLabel }}
        </span>
      </div>
    </v-col>
    <v-col v-if="authStore.organisations.length != 0" lg="4" md="5" cols="12">
      <template v-if="!singleOrgOverview">
        <v-row>
          <v-col cols="12" class="pa-0">
            <v-autocomplete
              v-model="selectedOrg"
              class="org-selector"
              :items="authStore.organisations"
              density="comfortable"
              label="Organisatie"
              return-object
              item-title="name"
              rounded="lg"
              variant="outlined"
              hide-details
              @update:model-value="authStore.selectOrganisation($event.org_id)"
            />
          </v-col>
        </v-row>
      </template>
      <v-row>
        <v-col
          :cols="authStore.canAddRecord ? '6' : '12'"
          class="pl-0 pt-3 pr-2"
        >
          <download-dropdown />
        </v-col>
        <v-col v-if="authStore.canAddRecord" cols="6" class="pl-2 pt-3 pr-0">
          <v-btn
            class="text-lowercase block new-algorithm-button"
            color="blue-darken-2"
            rounded="lg"
            flat
            block
            @click="navigateToForm"
          >
            <v-icon class="mr-2" size="21" aria-hidden="true">
              mdi-playlist-plus
            </v-icon>
            <span class="btn-title"> Nieuw algoritme </span>
          </v-btn>
        </v-col>
      </v-row>
    </v-col>
  </v-row>
  <v-row v-if="!algorithmStore.loaded || authStore.loading">
    <v-col cols="12" align="center">
      <div
        role="status"
        aria-label="Algoritmen worden geladen, een moment geduld."
      >
        <v-progress-circular
          indeterminate
          :size="64"
          :width="6"
          aria-hidden="true"
        />
      </div>
    </v-col>
  </v-row>
  <v-row v-else>
    <v-col v-if="algorithms.length > 0">
      <section aria-labelledby="overview-title">
        <v-data-table
          items-per-page="-1"
          :headers="headers"
          :items="algorithms"
          item-value="lars"
          item-title="name"
          class="pa-6 hover"
          @click:row="navigateToForm"
        >
          <template #item.actions="item">
            <v-hover>
              <div class="d-flex d-align-end">
                <v-btn
                  size="small"
                  class="me-2"
                  color="blue-darken-2"
                  variant="tonal"
                  :aria-label="`${item?.item.name} bewerken`"
                >
                  <v-icon icon="mdi-lead-pencil" size="20" aria-hidden="true" />
                </v-btn>
                <download-dropdown variant="v-btn" :lars="item?.item.lars" />
              </div>
            </v-hover>
          </template>
        </v-data-table>
      </section>
    </v-col>
    <v-col v-else-if="!authStore.me?.id" class="light-border text-center">
      <output>
        Je account is nog niet geactiveerd. Neem contact op met de beheerder van
        het Algoritmeregister.
      </output>
    </v-col>
    <v-col
      v-else-if="authStore.organisations.length == 0"
      class="light-border text-center"
    >
      <output>
        Je bent nog niet aan een organisatie gekoppeld. Neem contact op met de
        beheerder om rechten tot een organisatie te verkrijgen.
      </output>
    </v-col>
    <v-col v-else class="light-border text-center">
      <output>
        Dit overzicht is nog leeg. Voer een eerste algoritmebeschrijving in.
      </output>
    </v-col>
  </v-row>
</template>

<script lang="ts" setup>
import DownloadDropdown from '@/components/features/algorithm/DownloadDropdown.vue'
import { useAuthStore } from '@/store/auth'
import { useAlgorithmStore } from '@/store/overview'

import { Algorithm } from '@/types/algorithm'
import { Organisation } from '@/types/organisation'
import { useFormDataStore } from '@/store/form-data'

const router = useRouter()
const authStore = useAuthStore()
const algorithmStore = useAlgorithmStore()
const dataStore = useFormDataStore()

dataStore.unsavedChanges = false

const selectedOrg = ref<Organisation>()
if (authStore.selectedOrg) {
  algorithmStore.fetchAlgorithms(authStore.selectedOrg)
  selectedOrg.value = authStore.selectedOrg
}

const algorithms = computed<Algorithm[]>(() => {
  return algorithmStore.algorithmsFormatted
})
const headers = [
  { title: 'Naam', key: 'name' },
  { title: 'Status', key: 'overviewStatus' },
  { title: 'Laatst bewerkt', key: 'last_update_dt_formatted' },
  { title: 'Door', key: 'last_update_by' },
  { title: 'Standaard', key: 'schema_version' },
  { title: 'ID', key: 'lars' },
  { title: 'Actie', key: 'actions', sortable: false },
]

const navigateToForm = (_: Event, data: { item: Algorithm }) => {
  const lars = data?.item.lars
  const algVersionId = data?.item.alg_version_id
  if (lars) {
    router.push({ name: 'algorithm.edit', params: { lars, algVersionId } })
  } else {
    router.push({ name: 'algorithm.create' })
  }
}

const flowLabels: Record<string, string> = {
  self_publish_two: '4-ogen principe',
}
const flowLabel = computed(
  () => flowLabels[authStore.selectedOrg?.flow ?? ''] ?? ''
)

const singleOrgOverview = computed(() => authStore.organisations.length == 1)

watch(
  () => authStore.selectedOrg,
  () => algorithmStore.fetchAlgorithms(authStore.selectedOrg!)
)
</script>

<style scoped lang="scss">
:deep(.v-data-table-footer) {
  display: none !important;
}

:deep(.v-table),
.light-border {
  border: 1.3px solid #e0e0e0;
  border-radius: 4px;
  overflow: hidden;
  th {
    font-size: 1.45rem;
    color: #333333 !important;
  }
}

.new-algorithm-button {
  min-height: 48px;
}

:deep(.org-selector) {
  width: 100%;
  .v-input__append {
    padding-top: 0px;
  }
}
</style>
