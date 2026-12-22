<template>
  <div>
    <div aria-live="polite" aria-atomic="true" class="visually-hidden">
      {{ pending ? 'Laden…' : '' }}
    </div>
    <AkGlossaryList v-if="data && data.length > 0" :terms="data" />
    <p v-else-if="error">De woordenlijst kon niet worden geladen.</p>
  </div>
</template>

<script setup lang="ts">
import algoritmekaderService from '@/services/algoritmekader'
import AkGlossaryList from '@/components/algoritmekader/AkGlossaryList.vue'

const { data, pending, error } = algoritmekaderService.getGlossary()
</script>
