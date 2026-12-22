<template>
  <div v-if="groups.length > 0" class="ak-tags">
    <div v-for="group in groups" :key="group.label" class="ak-tags__group">
      <span class="ak-tags__group-label">{{ group.label }}:</span>
      <ul class="ak-tags__badge-list">
        <li v-for="term in group.terms" :key="term.id" class="ak-tags__badge">
          {{ term.label }}
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup lang="ts">
import type {
  AkPageTags as AkPageTagsData,
  AkTaxonomyTerm,
} from '@/services/algoritmekader'

// Replaces the `<!-- tags -->`/`<!-- tags-ai-act -->` macro placeholders
// (brok 3.4). Deliberately simplified for this MVP: no `urn`/id badge (a
// technical self-reference of little value to a reader already on the
// page), and no Beslishulp-modal link for AI-Act vereisten (brok 3.6 does
// not exist yet) -- just the badges themselves. "niet-van-toepassing"/
// "uitzondering-van-toepassing" values are already excluded server-side
// (AkPageRepository._tags_for_page).
const props = defineProps<{
  tags: AkPageTagsData
  variant: 'default' | 'ai-act'
}>()

type Group = { label: string; terms: AkTaxonomyTerm[] }

const groups = computed<Group[]>(() => {
  const candidates: Group[] =
    props.variant === 'ai-act'
      ? [
          { label: 'Soort toepassing', terms: props.tags.soort_toepassing },
          { label: 'Risicogroep', terms: props.tags.risicogroep },
          { label: 'Rol (AI-verordening)', terms: props.tags.rol_ai_act },
          {
            label: 'Transparantieverplichting',
            terms: props.tags.transparantieverplichting,
          },
          { label: 'Systeemrisico', terms: props.tags.systeemrisico },
        ]
      : [
          { label: 'Levenscyclus', terms: props.tags.levenscyclus },
          { label: 'Rollen', terms: props.tags.rollen },
          { label: 'Onderwerp', terms: props.tags.onderwerp },
        ]
  return candidates.filter((group) => group.terms.length > 0)
})
</script>

<style scoped>
.ak-tags {
  margin: 0 0 1.5em;
}

.ak-tags__group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5em;
  margin: 0 0 0.5em;
}

.ak-tags__group-label {
  font-weight: 700;
}

.ak-tags__badge-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5em;
  margin: 0;
  padding: 0;
  list-style: none;
  min-width: 0;
}

.ak-tags__badge {
  background: #e5f1f9;
  border-radius: 1em;
  padding: 0.15em 0.85em;
  font-size: 0.9em;
  overflow-wrap: break-word;
  min-width: 0;
}
</style>
