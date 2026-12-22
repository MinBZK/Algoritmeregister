<template>
  <nav class="ar-breadcrumb" aria-label="Kruimelpad">
    <template v-for="(item, index) in items" :key="index">
      <router-link v-if="item.to && index < items.length - 1" :to="item.to">
        {{ item.label }}
      </router-link>
      <span
        v-else
        :aria-current="index === items.length - 1 ? 'page' : undefined"
      >
        {{ item.label }}
      </span>
      <span v-if="index < items.length - 1" aria-hidden="true">/</span>
    </template>
  </nav>
</template>

<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

export interface BreadcrumbItem {
  label: string
  to?: RouteLocationRaw
}

defineProps<{ items: BreadcrumbItem[] }>()
</script>
