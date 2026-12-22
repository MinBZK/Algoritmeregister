<template>
  <div class="ar-stats">
    <div v-for="stat in stats" :key="stat.label" class="ar-stat">
      <p class="ar-stat__value">{{ stat.value }}</p>
      <p class="ar-stat__label">{{ stat.label }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
export interface Stat {
  value: string | number
  label: string
}

defineProps<{ stats: Stat[] }>()
</script>
