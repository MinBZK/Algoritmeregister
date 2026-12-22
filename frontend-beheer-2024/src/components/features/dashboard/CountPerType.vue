<template>
  <div>
    <div class="block-info">
      <div class="rows">
        <h3>Algoritmes in het register per informatietype</h3>

        <div class="row button--block">
          <div>
            <select
              v-model="listValue"
              class="width-100"
              aria-describedby="select-helptext-1"
            >
              <option
                v-for="column in columns"
                :key="column.key"
                :value="column.key"
              >
                {{ column.label }}
              </option>
            </select>
          </div>
        </div>

        <div class="row">
          <v-data-table
            :headers="headers"
            :items="parsedCountData"
            hide-default-footer
            :items-per-page="-1"
            aria-label="Samenvatting per informatietype"
          >
            <template #item.descriptor="item">
              <span class="word-break">{{ item!.value }}</span>
            </template>
            <template #item.count="item">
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
import { getCount } from '@/services/algorithms'

const props = defineProps<{
  nAlgorithms: number
  columns: { column_name: string; is_nullable: string }[]
}>()

const interestingColumns: string[] = [
  'organization',
  'department',
  'type',
  'category',
  'status',
  'competent_authority',
  'dpia',
  'iama',
  'area',
  'mprd',
  'standard_version',
]

const labelMap: { [key: string]: string } = {
  organization: 'Organisatie',
  department: 'Afdeling',
  type: 'Type algoritme',
  category: 'Beleidsterrein',
  status: 'Status',
  competent_authority: 'Bevoegde autoriteit',
  dpia: 'Data Protection Impact Assessment (DPIA)',
  iama: 'Impact Assessment Mensenrechten en Algoritmes (IAMA)',
  area: 'Geografisch gebied',
  mprd: 'Koppelingen met basisregistraties',
  standard_version: 'Schema',
}

const columns = computed(() =>
  props.columns
    .filter((column) => interestingColumns.includes(column.column_name))
    .map((column) => ({
      key: column.column_name,
      label: labelMap[column.column_name],
    }))
)

const headers = [
  { title: 'Waarde', key: 'descriptor' },
  { title: 'Aantal', key: 'count' },
  { title: 'Percentage', key: 'fraction' },
]

const countData =
  ref<Array<{ descriptor: string; count: number; fraction: number }>>()

const listValue = ref(interestingColumns[0])
const selectType = async () => {
  const response = await getCount(listValue.value || 'organisation')

  countData.value = response.data.map((data) => {
    const result = {
      descriptor: data.descriptor,
      count: data.count,
      fraction: Math.floor((data.count / props.nAlgorithms) * 100),
    }
    return result
  })
}

const parsedCountData = computed(() => {
  return countData.value?.map((data) => {
    const parsedValue = () => {
      if (data.descriptor === '' || data.descriptor === null) {
        return 'Veld niet ingevuld'
      } else if (typeof data.descriptor === 'boolean') {
        return data.descriptor === true ? 'Ja' : 'Nee'
      } else {
        return data.descriptor
      }
    }
    return {
      descriptor: parsedValue(),
      count: data.count,
      fraction: data.fraction,
    }
  })
})

selectType()
watch(listValue, () => {
  selectType()
})
</script>

<style scoped lang="scss">
.block-info {
  max-width: 100%;
}
.word-break {
  word-break: break-word;
}
.select-block {
  display: block;
}

.width-100 {
  width: 100%;
}
/* Style the select element to hide default dropdown arrow */
select {
  -webkit-appearance: none; /* For Safari */
  -moz-appearance: none; /* For Firefox */
  appearance: none; /* Standard */
  background-color: white;
  background-image: url('data:image/svg+xml;charset=US-ASCII,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 5"><path fill="%23666" d="M0 0h4L2 5z"/></svg>');
  background-repeat: no-repeat;
  background-position: right 10px center;
  background-size: 10px;
  padding: 8px;
  width: 100%;
  border: 1px solid #ccc;
  border-radius: 4px;
}

/* Optional hover/focus effect */
select:hover,
select:focus {
  border-color: #888;
}
</style>
