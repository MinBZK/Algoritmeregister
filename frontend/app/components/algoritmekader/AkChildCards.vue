<template>
  <ul v-if="children.length > 0" class="ak-child-cards">
    <li v-for="child in children" :key="child.id" class="ak-child-cards__item">
      <NuxtLink :to="toRoute(child.path)" class="ak-child-cards__link">
        <h2 class="ak-child-cards__title">{{ child.title }}</h2>
        <p v-if="child.summary" class="ak-child-cards__summary">
          {{ child.summary }}
        </p>
      </NuxtLink>
    </li>
  </ul>
</template>

<script setup lang="ts">
import type { AkPageTreeNode } from '@/services/algoritmekader'

// Replaces the "grid cards" Markdown-in-HTML blocks the ETL strips out of
// body (brok 2.1's grid-cards companion) -- the child pages + their blurbs
// already exist structurally in the navigation tree, so this renders that
// instead of relying on generic HTML rendering of a mechanical block.
defineProps<{
  children: AkPageTreeNode[]
}>()

const localePath = useLocalePath()

const toRoute = (path: string) =>
  localePath(path === '/index' ? '/algoritmekader' : `/algoritmekader${path}`)
</script>

<style scoped>
.ak-child-cards {
  list-style: none;
  margin: 1.5em 0 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 1em;
}

.ak-child-cards__link {
  display: block;
  height: 100%;
  padding: 1em;
  border: 1px solid #d5d5d5;
  border-radius: 4px;
  text-decoration: none;
}

.ak-child-cards__title {
  font-size: 1.1em;
  margin: 0 0 0.5em;
  text-decoration: underline;
}

.ak-child-cards__summary {
  margin: 0;
}
</style>
