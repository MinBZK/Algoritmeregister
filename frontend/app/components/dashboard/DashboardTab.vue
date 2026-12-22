<template>
  <div :id="id" ref="tabContainer" class="tab">
    <h2 class="tab-heading">
      <button
        type="button"
        :class="['toggle', { clicked: modelValue }]"
        :aria-expanded="modelValue ? 'true' : 'false'"
        :aria-controls="panelId"
        :aria-label="tabLabel"
        @click="handleClick()"
      >
        <span class="width-78">
          <img :src="icon" alt="" class="prepend-icon" />
          <span class="tab-title font-20px">{{ title }}</span>
        </span>
        <slot name="append">
          <span>
            <span class="count" :aria-label="countLabel">{{ count }}</span>
            <span class="arrow" aria-hidden="true">{{
              modelValue ? '▲' : '▼'
            }}</span>
          </span>
        </slot>
      </button>
    </h2>
    <template v-if="modelValue">
      <div :id="panelId" class="content">
        {{ description }}
        <br />
        <b v-if="clickOn && isMobile">{{ clickOn }}</b>
        <slot name="default" />
        <div v-internal-links v-html="legendaDescription"></div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'

const props = withDefaults(
  defineProps<{
    id?: string
    modelValue: boolean
    title?: string
    count?: number | string
    countUnit?: string
    description?: string
    legendaDescription?: string
    clickOn?: string
    icon: string
  }>(),
  {
    id: '',
    title: '',
    count: '',
    countUnit: '',
    clickOn: '',
    description: '',
    legendaDescription: '',
  }
)
const { t } = useI18n()
const isMobile = useMobileBreakpoint().medium
const tabContainer = ref<HTMLElement | null>(null)

const panelId = computed(
  () => `dashboard-tab-panel-${props.title.replace(/\s+/g, '-').toLowerCase()}`
)

const countLabel = computed(() => {
  if (props.count === '' || !props.countUnit) return ''
  return `${props.count} ${props.countUnit}`
})

const tabLabel = computed(() =>
  countLabel.value
    ? unescapeI18nParam(
        t('dashboard.tabLabel', { title: props.title, count: countLabel.value })
      )
    : props.title
)

const emit =
  defineEmits<(e: 'update:modelValue', modelValue: boolean) => void>()

const handleClick = () => {
  emit('update:modelValue', !props.modelValue)
  // Use nextTick to ensure DOM updates before accessing tabContainer
  nextTick(() => {
    if (tabContainer.value) {
      tabContainer.value.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  })
}
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;

.tab {
  background-color: colors.$tertiary;
  margin: 10px 0;
  border: 2px solid transparent;
  border-radius: 8px;
}

.content {
  padding: 20px;
}

.tab-heading {
  margin: 0;
  font-size: inherit;
  font-weight: inherit;
  line-height: inherit;
}

.tab-title {
  font-weight: 700;
  line-height: 1.25;
}

.toggle {
  margin: 0;
  color: inherit;
  font: inherit;
  text-align: start;
  cursor: pointer;
  transition: background-color 0.5s ease;
  padding: 10px;
  display: inline-flex;
  justify-content: space-between;
  width: 100%;
  border: 2px solid transparent;
  border-radius: 8px;
  background-color: colors.$tertiary;

  &:hover {
    border: dotted 2px colors.$primary-darker;
  }

  &.clicked {
    border-radius: 8px 8px 0 0;
    border-bottom: solid 1px rgba(21, 66, 115, 0.5);
  }
}
.count {
  margin-right: 10px;
  font-weight: bold;
}

.prepend-icon {
  float: left;
  width: 24px;
  height: 24px;
  margin-right: 5px;
  vertical-align: middle;
}

.font-20px {
  font-size: 20px;
}

.arrow[aria-hidden='true'] {
  display: inline !important;
}

.width-78 {
  width: 78%;
  display: flex;
}
</style>
