<template>
  <!-- The design's toast. The live region is always in the DOM so screen
       readers announce a message the moment it is added; errors interrupt
       (alert), everything else waits its turn (status). -->
  <div
    class="ar-toast"
    :class="{
      'is-visible': snackbarStore.show,
      'ar-toast--error': isError,
    }"
    :role="isError ? 'alert' : 'status'"
    :aria-live="isError ? 'assertive' : 'polite'"
    aria-atomic="true"
  >
    <template v-if="snackbarStore.show">
      <ArIcon :name="isError ? 'alert' : 'check'" class="ar-toast__icon" />
      <div>
        {{ snackbarStore.activeItem?.message }}
        <ul v-if="snackbarStore.activeItem?.list?.length">
          <li v-for="message in snackbarStore.activeItem.list" :key="message">
            {{ message }}
          </li>
        </ul>
      </div>
      <button
        type="button"
        class="ar-toast__close"
        @click="snackbarStore.showNext()"
      >
        Sluiten
      </button>
    </template>
  </div>
</template>

<script setup lang="ts">
import ArIcon from '@/components/ui/ArIcon.vue'
import { SnackbarTheme, useSnackbarStore } from '@/store/snackbar'

const snackbarStore = useSnackbarStore()

const isError = computed(
  () => snackbarStore.activeItem?.theme === SnackbarTheme.error
)
</script>

<style scoped>
/* The design's toast is display-only; this one has a close button, so it
   must accept clicks while visible. */
.ar-toast.is-visible {
  pointer-events: auto;
  max-width: min(40rem, calc(100vw - 3rem));
}

.ar-toast__icon {
  width: 1rem;
  height: 1rem;
  flex: none;
}
</style>
