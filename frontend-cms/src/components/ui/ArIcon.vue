<template>
  <!-- Decorative by default: every button that uses an icon carries its own
       text or aria-label. -->
  <svg aria-hidden="true" focusable="false"><use :href="`#i-${name}`" /></svg>
</template>

<script setup lang="ts">
import type { IconName } from './icons'

defineProps<{ name: IconName }>()
</script>
