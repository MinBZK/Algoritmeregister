<template>
  <div v-if="data && data.results.length">
    <h2>
      {{
        data.results.length === 1
          ? t('similarAlgorithm')
          : t('similarAlgorithms')
      }}
    </h2>
    <div class="result--list result--list__data">
      <ul>
        <li v-for="algoritme in data.results" :key="algoritme.lars">
          <GenericResultCard :algoritme="algoritme" :similar-algo-result="true">
          </GenericResultCard>
        </li>
      </ul>
    </div>
  </div>
</template>
<script setup lang="ts">
import { Language } from '@/types/algoritme'
import algoritmeService from '@/services/algoritme'
const { t } = useI18n()

const props = defineProps<{
  lars: string
}>()

const { data } = await algoritmeService.getSimilar(props.lars, Language.NLD)
</script>
<style scoped>
ul {
  list-style-type: none;
}
</style>
