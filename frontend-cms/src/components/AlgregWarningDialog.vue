<template>
  <v-dialog v-model="model" width="440">
    <v-card>
      <v-card-title class="dialog-title">{{ title }}</v-card-title>
      <v-card-text class="dialog-text">
        <slot>
          <!-- default content -->
          Weet u zeker dat u wilt doorgaan?
        </slot>
      </v-card-text>
      <v-card-actions class="justify-end">
        <button
          type="button"
          class="ar-button ar-button--secondary"
          @click="emit('update:modelValue', false)"
        >
          Annuleren
        </button>
        <button
          type="button"
          class="ar-button ar-button--primary"
          @click="confirm"
        >
          Doorgaan
        </button>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script setup lang="ts">
// Originally copied from frontend-beheer-2024/src/components/AlgregWarningDialog.vue
// (see the internal design notes, D1's "over te nemen" list); the
// look now follows the CMS design, see the internal design notes.
interface Props {
  modelValue: boolean
  title?: string
}
const props = withDefaults(defineProps<Props>(), {
  title: 'Waarschuwing',
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: boolean): void
  (e: 'confirmed'): void
}>()
const model = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const confirm = () => {
  emit('update:modelValue', false)
  emit('confirmed')
}
</script>

<style scoped>
.dialog-title {
  white-space: normal;
}

.dialog-text {
  font-size: var(--ar-size-14);
  color: var(--ar-text-muted);
}
</style>
