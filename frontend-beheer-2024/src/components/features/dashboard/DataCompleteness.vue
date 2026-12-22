<template>
  <div>
    <div class="block-info">
      <div class="rows">
        <h3>Mate van compleetheid</h3>
        <div class="row">
          <v-data-table
            :headers="headers"
            :items="aggregates"
            :loading="loading"
            hide-default-footer
            :items-per-page="-1"
            aria-label="Mate van compleetheid"
          >
            <template #item.value="item">
              <b>{{ item!.value }}</b>
            </template>
            <template #item.fraction="item"> {{ item!.value }}% </template>
          </v-data-table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { getCountWithFilledColumns } from '@/services/algorithms'

const props = defineProps<{
  nAlgorithms: number
}>()

const headers = [
  { title: 'Waarde', key: 'label' },
  { title: 'Aantal', key: 'value' },
  { title: 'Percentage', key: 'fraction' },
]

const aggregates = ref<{ label: string; value: number; fraction: number }[]>([])
const loading = ref(true)

const setAggregates = async () => {
  const result = await getCountWithFilledColumns('*')
  const nFullyComplete = result.data
  const nPartial = props.nAlgorithms - nFullyComplete
  const fractionComplete = props.nAlgorithms
    ? Math.round((nFullyComplete / props.nAlgorithms) * 100)
    : 0
  aggregates.value = [
    {
      label: 'Alle velden ingevuld',
      value: nFullyComplete,
      fraction: fractionComplete,
    },
    {
      label: 'Gedeeltelijk ingevuld',
      value: nPartial,
      fraction: props.nAlgorithms ? 100 - fractionComplete : 0,
    },
  ]
  loading.value = false
}

onMounted(setAggregates)
</script>

<style scoped lang="scss">
.block-info {
  max-width: 100%;
}
</style>
