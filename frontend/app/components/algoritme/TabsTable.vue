<template>
  <div class="tabs" data-decorator="init-tabs">
    <AlgoritmeAppTabs
      v-if="activeKey"
      v-model:active-tab="activeKey"
      :tab-properties="tabProperties"
    />
    <div
      :id="`panel-${currentTabIndex + 1}`"
      role="tabpanel"
      :aria-labelledby="`tab-${currentTabIndex + 1}`"
      tabindex="0"
    >
      <AlgoritmeAppTable
        :table-properties="activeProperties"
        :caption="activeGroupLabel"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { AlgorithmDisplay } from '~~/types/algoritme'

const props = defineProps<{
  tabsTableProperties: AlgorithmDisplay[]
}>()

const tabProperties = computed(() =>
  props.tabsTableProperties.map((group) => {
    return {
      key: group.key,
      keyLabel: group.keyLabel,
    }
  })
)

const activeKey = ref<string>(
  useRoute().hash.slice(1) || props.tabsTableProperties[0]?.key || ''
)

const currentTabIndex = computed(() =>
  props.tabsTableProperties.findIndex((g) => g.key === activeKey.value)
)

const activeProperties = computed(
  () =>
    props.tabsTableProperties.filter(
      (groupedProperty) => groupedProperty.key === activeKey.value
    )[0]?.properties || []
)

const activeGroupLabel = computed(
  () =>
    props.tabsTableProperties.find((group) => group.key === activeKey.value)
      ?.keyLabel
)

watch(props, () => {
  if (!activeKey.value) {
    activeKey.value = props.tabsTableProperties[0]?.key || ''
  }
})
</script>
