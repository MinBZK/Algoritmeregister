<template>
  <v-navigation-drawer
    v-model="layoutStore.showTemplateDrawer"
    temporary
    location="right"
    :width="450"
    color="grey-background"
  >
    <v-toolbar class="mx-2 pr-3" color="grey-background">
      <v-toolbar-title>
        <strong ref="drawerTitle" tabindex="-1"> Kies een sjabloon </strong>
      </v-toolbar-title>
      <v-btn
        icon
        aria-label="Sluiten"
        @click.stop="layoutStore.showTemplateDrawer = false"
      >
        <v-icon aria-hidden="true"> mdi-close </v-icon>
      </v-btn>
    </v-toolbar>
    <v-container class="mx-2 pr-6 pt-0">
      <v-select
        v-model="selectedSupplier"
        class="mt-1"
        return-object
        variant="outlined"
        item-title="name"
        rounded="lg"
        label="Kies een leverancier"
        :items="suppliers"
        density="comfortable"
        @update:model-value="selectedAlgorithm = undefined"
      />
      <v-select
        v-if="selectedSupplier && selectedSupplier.algorithm_descriptions"
        v-model="selectedAlgorithm"
        class="mt-1"
        rounded="lg"
        variant="outlined"
        density="comfortable"
        label="Kies een sjabloon"
        :items="selectedSupplier.algorithm_descriptions"
        item-title="name"
        return-object
      />
      <algreg-button
        theme="primary"
        :disabled="!selectedAlgorithm"
        class="add-sjabloon-button"
        aria-describedby="sjabloon-warning"
        @confirm="confirm"
      >
        Sjabloon Invoegen
      </algreg-button>
      <div class="explainer mt-3">
        <span>
          Sommige leveranciers hebben al een beschrijving van hun algoritmes
          aangeleverd. Deze kan je hier selecteren als startpunt voor jouw eigen
          algoritmebeschrijving.
        </span>
        <div id="sjabloon-warning" class="color-red-text-decoration mt-3">
          <span class="sr-only">Waarschuwing: </span>
          Let op! Deze actie overschrijft de huidige data in het formulier.
        </div>
      </div>
    </v-container>
  </v-navigation-drawer>
</template>

<script setup lang="ts">
import { useLayoutStore } from '@/store/layout'
import { useFormDataStore } from '@/store/form-data'

import AlgregButton from '@/components/AlgregButton.vue'
import { AlgorithmDescription, Supplier } from '@/types/templates'
import { getTemplate, getTemplateList } from '@/services/templates'
import { Language } from '@/types/misc'

const dataStore = useFormDataStore()
const layoutStore = useLayoutStore()

const standardVersion = computed(() => dataStore.data.standard_version)

const suppliers = ref<Supplier[]>([])

const getSuppliers = async () =>
  (suppliers.value = (
    await getTemplateList(standardVersion.value, Language.NLD)
  ).data)

const selectedSupplier = ref<Supplier | undefined>(undefined)
const selectedAlgorithm = ref<AlgorithmDescription | undefined>(undefined)
const drawerTitle = ref<HTMLElement | null>(null)

const confirm = async () => {
  if (!selectedAlgorithm.value) return

  const algorithm = await getTemplate(
    standardVersion.value,
    selectedAlgorithm.value?.id,
    Language.NLD
  )
  dataStore.data = algorithm.data
  returnFocusEl = null
  layoutStore.showTemplateDrawer = false
  nextTick(() => {
    const firstField = document.querySelector<HTMLElement>(
      '.form-field-wrapper input, .form-field-wrapper textarea'
    )
    firstField?.focus()
  })
}

const openWatcher = computed(() => layoutStore.showTemplateDrawer)
let returnFocusEl: HTMLElement | null = null
watch(openWatcher, () => {
  if (openWatcher.value) {
    returnFocusEl = document.activeElement as HTMLElement
    getSuppliers()
    nextTick(() => {
      drawerTitle.value?.focus()
    })
  } else {
    nextTick(() => {
      returnFocusEl?.focus()
      returnFocusEl = null
    })
  }
})
</script>

<style scoped lang="scss">
.explainer {
  font-size: 0.75em !important;
}

.color-red-text-decoration {
  color: rgb(232, 0, 0);
  font-weight: bold;
}

.add-sjabloon-button {
  width: 60% !important;
}
</style>
