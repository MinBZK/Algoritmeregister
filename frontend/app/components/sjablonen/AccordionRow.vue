<template>
  <div class="accordion-row">
    <button
      type="button"
      class="supplier-header"
      :aria-expanded="templateData.isExpanded ? 'true' : 'false'"
      :aria-controls="`accordion-content-${templateData.name}`"
      :aria-label="accordionLabel"
      @click="emit('toggle')"
    >
      <span>{{ templateData.name }}</span>
      <span class="header-right">
        <span class="count" :aria-label="countLabel">{{
          templateData.algorithm_descriptions.length
        }}</span>
        <span class="arrow" aria-hidden="true">{{
          templateData.isExpanded ? '▲' : '▼'
        }}</span>
      </span>
    </button>
    <div
      v-if="templateData.isExpanded"
      :id="`accordion-content-${templateData.name}`"
      class="supplier-templates"
    >
      <ul>
        <li
          v-for="template in templateData.algorithm_descriptions"
          :key="template.id"
        >
          <NuxtLink :to="localePath({ path: `/sjablonen/${template.id}` })">{{
            template.name
          }}</NuxtLink>
        </li>
      </ul>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { SupplierWithOpen } from '@/types/sjablonen'
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'
const localePath = useLocalePath()
const { t } = useI18n()

const props = defineProps<{
  templateData: SupplierWithOpen
}>()

const emit = defineEmits<(e: 'toggle') => void>()

const countLabel = computed(() => {
  const n = props.templateData.algorithm_descriptions.length
  return n === 1
    ? t('templates.templateCountSingular')
    : t('templates.templateCountPlural', { n })
})

const accordionLabel = computed(() =>
  unescapeI18nParam(
    t('templates.accordionLabel', {
      name: props.templateData.name,
      count: countLabel.value,
    })
  )
)
</script>

<style scoped langs="scss">
.accordion-row {
  border-bottom: 1px solid #eee;
}

.count {
  margin-right: 10px;
  font-weight: bold;
}

.supplier-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  cursor: pointer;
  user-select: none;
  padding: 0.5em;
  font-size: 18px;
  font-weight: bold;
  /* Native <button> gives Enter/Space activation and focus handling for free,
     but drags in user-agent chrome; these resets keep it rendering exactly as
     the <div> did. */
  width: 100%;
  box-sizing: border-box;
  background: none;
  border: none;
  font-family: inherit;
  /* The UA stylesheet forces line-height:normal on buttons, which made the row
     6px shorter than the div it replaced. */
  line-height: inherit;
  color: inherit;
  text-align: left;
}

.supplier-templates {
  margin-left: 1.8em;
  padding: 0.5em 0;
}
.supplier-templates ul {
  list-style: none;
}

.arrow {
  font-size: 20px;
}
.arrow[aria-hidden='true'] {
  display: inline !important;
}
</style>
