<template>
  <v-dialog v-model="open" max-width="640" scrollable>
    <v-card>
      <v-card-title>Afkorting kiezen</v-card-title>

      <v-card-text>
        <p class="ar-field__hint picker-intro">
          {{ intro }} Het nummer is het eerstvolgende vrije nummer voor die
          afkorting.
        </p>
        <p v-if="loading" class="ar-field__hint">Afkortingen laden…</p>
        <ul v-else class="picker-list">
          <li v-for="code in codes" :key="code.code">
            <button
              type="button"
              class="picker-item"
              :aria-label="`${code.code}, ${code.label}, ${inUse(code.count)}. Wordt ${code.next_urn}`"
              @click="choose(code)"
            >
              <code class="picker-code">{{ code.code }}</code>
              <span class="picker-label">{{ code.label }}</span>
              <span class="picker-meta">
                {{ inUse(code.count) }} · wordt
                <code>{{ code.next_urn }}</code>
              </span>
            </button>
          </li>
        </ul>
      </v-card-text>

      <v-card-actions class="justify-end">
        <button
          type="button"
          class="ar-button ar-button--secondary"
          @click="open = false"
        >
          Sluiten
        </button>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
import { getUrnCodes } from '@/services/ak-pages'
import { useSnackbarStore, SnackbarTheme } from '@/store/snackbar'
import type { AkUrnCode, AkUrnPageType } from '@/types/ak'

const props = defineProps<{ pageType: AkUrnPageType }>()
const open = defineModel<boolean>({ required: true })
const emit = defineEmits<{ choose: [code: AkUrnCode] }>()

const snackbar = useSnackbarStore()
const codes = ref<AkUrnCode[]>([])
const loading = ref(false)

const intro = computed(() =>
  props.pageType === 'VEREISTE'
    ? 'Bij een vereiste bepaalt de afkorting de kolom Wetgeving.'
    : 'Bij een maatregel staat de afkorting voor de fase in de levenscyclus.'
)

const inUse = (count: number) =>
  count === 0 ? 'nog niet in gebruik' : `${count} in gebruik`

watch(open, async (isOpen) => {
  if (!isOpen) return
  loading.value = true
  try {
    codes.value = (await getUrnCodes(props.pageType)).data
  } catch {
    snackbar.add({
      message: 'De afkortingen konden niet worden geladen.',
      theme: SnackbarTheme.error,
    })
    open.value = false
  } finally {
    loading.value = false
  }
})

function choose(code: AkUrnCode) {
  open.value = false
  emit('choose', code)
}
</script>

<style scoped>
.picker-intro {
  margin-bottom: var(--ar-space-4);
}

.picker-list {
  display: grid;
  gap: var(--ar-space-2);
  list-style: none;
  padding: 0;
  margin: 0;
}

.picker-item {
  display: grid;
  grid-template-columns: 4rem 1fr;
  gap: var(--ar-space-1) var(--ar-space-3);
  width: 100%;
  padding: var(--ar-space-2) var(--ar-space-3);
  border: var(--ar-border-hairline) solid var(--ar-border-subtle);
  border-radius: var(--ar-radius-lg);
  background: var(--ar-surface-raised);
  color: var(--ar-text-default);
  text-align: left;
  transition: border-color var(--ar-duration-fast) var(--ar-ease);
}

.picker-item:hover {
  border-color: var(--ar-action-primary-bg);
}

.picker-code {
  grid-row: span 2;
  align-self: center;
  font-family: var(--ar-font-mono);
  font-weight: 700;
}

.picker-meta {
  font-size: var(--ar-size-12);
  color: var(--ar-text-subtle);
}
</style>
