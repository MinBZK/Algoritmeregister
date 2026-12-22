<template>
  <span v-if="isTableItemType(type)" class="ar-type">
    {{ ITEM_LABELS[type].one }}
  </span>
</template>

<script setup lang="ts">
import { ITEM_LABELS, isTableItemType } from '@/utils/ak-blocks'

defineProps<{ type: string }>()
</script>
