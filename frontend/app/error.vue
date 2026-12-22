<template v-show="supportingTextLoaded">
  <NuxtLayout>
    <div>
      <h1>{{ t('error.pageNotFound') }}</h1>
      <FormOverheidButton
        :label="t('error.goToHome')"
        @click="router.push(localePath({ path: '/' }))"
      />
    </div>
  </NuxtLayout>
</template>

<script setup lang="ts">
import { getAllContent } from '@/services/textLoader'

const router = useRouter()

const supportingTextLoaded = ref<boolean>(true)

// Use the shared fetch state
const { data: supportingText } = await getAllContent()

if (supportingText.value) {
  supportingTextLoaded.value = true
} else {
  supportingTextLoaded.value = false
}

const { t } = useI18n()
const localePath = useLocalePath()

// Use NuxtError type instead of Error for proper serialization
defineProps<{
  error: {
    statusCode?: number
    statusMessage?: string
    message?: string
    stack?: string
  }
}>()

const pageTitle = computed(() => t('error.pageNotFound'))

useHead({ title: pageTitle })
</script>
