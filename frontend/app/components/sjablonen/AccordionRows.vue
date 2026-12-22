<template>
  <div v-for="templateData in templatesData" :key="templateData.name">
    <SjablonenAccordionRow
      :template-data="templateData"
      @toggle="toggleSupplier(templateData)"
    ></SjablonenAccordionRow>
  </div>
</template>

<script setup lang="ts">
import type { SupplierWithOpen } from '@/types/sjablonen'

defineProps<{
  templatesData: SupplierWithOpen[]
}>()

const toggleSupplier = (templateData: SupplierWithOpen) => {
  templateData.isExpanded = !templateData.isExpanded
}
</script>
