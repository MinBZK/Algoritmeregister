<template>
  <span class="ar-status" :class="`ar-status--${variant}`">
    <slot>{{ label }}</slot>
  </span>
</template>

<script setup lang="ts">
import type { StatusVariant } from '@/utils/publicationStatus'

defineProps<{ variant: StatusVariant; label?: string }>()
</script>
