<template>
  <v-chip
    tabindex="0"
    prepend-icon="mdi-information-outline"
    class="chip-colours"
    rounded="pill"
    aria-describedby="status-chip-hint"
  >
    {{ currentChip.text }}
    <span class="sr-only"
      >. {{ currentChip.menuText }}. {{ nextStepText }}</span
    >
    <v-menu
      activator="parent"
      scroll-strategy="none"
      location="right center"
      offset="10"
      open-on-hover
      open-on-focus
    >
      <v-card
        class="rounded-card"
        max-width="300px"
        rounded="lg"
        color="rgba(243, 237, 247)"
      >
        <v-card-text>
          <p class="font-weight-bold my-2">
            {{ currentChip.text }}
          </p>
          {{ currentChip.menuText }}
        </v-card-text>
      </v-card>
    </v-menu>
  </v-chip>
  <output
    id="status-chip-hint"
    aria-live="polite"
    aria-atomic="true"
    class="sr-only"
  >
    {{ currentChip.menuText }}. {{ nextStepText }}
  </output>
</template>

<script setup lang="ts">
import { useFormDataStore } from '@/store/form-data'

const dataStore = useFormDataStore()
const state = computed(() => dataStore.data.state)

interface Chip {
  text: string
  menuText: string
  nextStepText: string
  backgroundColour: string
  backgroundColourHover: string
}

const currentChip = computed((): Chip => {
  // Show different chips based on the flow
  const flow = dataStore.orgFromData?.flow
  if (flow === 'ictu_last' || flow === 'self_publish_two') {
    if (state.value == 'STATE_1') return chips.notPublished!
    else if (state.value == 'STATE_2') return chips.released!
    else if (state.value == 'PUBLISHED') return chips.published!
  }
  if (state.value === undefined) return chips.notPublished!
  return chips.error!
})

const chips: Record<string, Chip> = {
  notPublished: {
    text: 'Niet gepubliceerd',
    menuText: 'Deze algoritmebeschrijving is nog niet gepubliceerd',
    nextStepText:
      'Als u tevreden bent met uw beschrijving, kunt u op de knop "Vrijgeven" klikken. U kunt uw beschrijving nog zo vaak aanpassen als u wilt voordat u deze vrijgeeft. Na het vrijgeven controleert een redacteur uw beschrijving voordat deze gepubliceerd wordt.',
    backgroundColour: '#ffa5a2',
    backgroundColourHover: 'rgb(255, 81, 81)',
  },
  released: {
    text: 'Vrijgegeven, wachten op goedkeuring',
    menuText:
      'Deze algoritmebeschrijving wordt op dit moment beoordeeld door een eindredacteur',
    nextStepText:
      'Er is geen actie vereist. Een eindredacteur beoordeelt momenteel uw beschrijving.',
    backgroundColour: '#fffd76',
    backgroundColourHover: 'rgb(246, 250, 24)',
  },
  published: {
    text: 'Gepubliceerd',
    menuText: 'Deze algoritmebeschrijving is gepubliceerd.',
    nextStepText:
      'Uw beschrijving is gepubliceerd en zichtbaar op het Algoritmeregister.',
    backgroundColour: '#91ff97',
    backgroundColourHover: 'rgb(82, 255, 30)',
  },
  error: {
    text: 'Er is iets foutgegaan',
    menuText:
      'Deze tekst hoor je niet te zien, neem aub contact op met de beheerder.',
    nextStepText: 'Neem contact op met de beheerder.',
    backgroundColour: 'red',
    backgroundColourHover: 'red',
  },
}

const nextStepText = computed(() => {
  if (currentChip.value === chips.notPublished && dataStore.unsavedChanges) {
    return 'U heeft wijzigingen. Deze kunt u opslaan met de knop "Opslaan".'
  }
  return currentChip.value.nextStepText
})

const backgroundColour = computed(() => currentChip.value.backgroundColour)
const hoveredBackground = computed(
  () => currentChip.value.backgroundColourHover
)
</script>

<style scoped lang="scss">
.chip-colours {
  background-color: v-bind(backgroundColour);
  &:hover {
    background-color: v-bind(hoveredBackground);
  }
  cursor: default;
}
</style>
