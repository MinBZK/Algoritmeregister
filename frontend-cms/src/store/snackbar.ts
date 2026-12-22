// Copied verbatim from frontend-beheer-2024/src/store/snackbar.ts -- see
// the internal design notes, D1's "over te nemen" list.

export enum SnackbarTheme {
  error = 'error',
  success = 'success',
}

export interface Notification {
  list?: string[]
  message: string
  theme?: SnackbarTheme
  duration?: number
}

export const useSnackbarStore = defineStore('snackbar', () => {
  const timeout = ref()
  const queue = ref<Notification[]>([])

  const show = computed(() => {
    if (queue.value.length > 0) return true
    return false
  })
  const activeItem = computed(() => {
    return queue.value[0]
  })

  function showNext() {
    clearTimeout(timeout.value)
    queue.value.shift()
  }
  function add(newItem: Notification) {
    queue.value.push(newItem)
  }

  watch(
    queue,
    async () => {
      if (queue.value.length === 0) {
        return
      }
      const duration = activeItem.value?.duration ?? 4000
      if (duration > 0) {
        timeout.value = setTimeout(() => {
          showNext()
        }, duration)
      }
    },
    { deep: true }
  )

  return { showNext, add, activeItem, show }
})
