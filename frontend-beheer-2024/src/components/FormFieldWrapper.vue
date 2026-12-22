<template>
  <div class="form-field-wrapper" :data-field-key="fieldKey">
    <div class="toolbar">
      <v-label :id="`field-label-${fieldKey}`">
        {{ fieldProperties.title }}
        <span
          v-if="fieldProperties.required"
          aria-hidden="true"
          class="color-red"
          >*</span
        >
        <span v-if="fieldProperties.required" class="sr-only">(verplicht)</span>
        <span v-if="fieldIndex && fieldTotal" class="sr-only"
          >, veld {{ fieldIndex }} van {{ fieldTotal }}</span
        >
      </v-label>
      <div class="top-right-block">
        <div
          v-if="fieldProperties.type !== 'fixed'"
          class="explainer-text"
          :class="{
            disabled: !!fieldProperties.fixedValue,
          }"
        >
          {{
            fieldProperties.show_always
              ? 'Dit veld wordt altijd getoond'
              : 'Dit veld wordt alleen getoond als het ingevuld is'
          }}
        </div>
        <v-btn
          flat
          variant="outlined"
          rounded="0"
          class="questionmark"
          :class="{
            disabled:
              !!fieldProperties.fixedValue || fieldProperties.type === 'fixed',
          }"
          :aria-label="`Hulptekst: ${fieldProperties.title}`"
          :aria-describedby="`field-full-instructions-${fieldKey}`"
        >
          <v-menu
            activator="parent"
            scroll-strategy="none"
            location="end center"
            offset="10"
            open-on-hover
            open-on-focus
          >
            <v-card
              rounded="0"
              max-width="300px"
              :text="fieldProperties.instructions"
              color="grey-lighten-2"
            />
          </v-menu>
          <v-icon aria-hidden="true"> mdi-help </v-icon>
        </v-btn>
      </div>
    </div>
    <div :id="`field-instructions-${fieldKey}`" class="sr-only">
      {{ fieldProperties.help_text }}
      <template
        v-if="fieldProperties.type === 'fixed' || fieldProperties.fixedValue"
      >
        Dit veld is automatisch ingevuld.
      </template>
    </div>
    <div :id="`field-full-instructions-${fieldKey}`" class="sr-only">
      {{ fieldProperties.instructions }}
    </div>
    <form-field-input
      :content="dataStore.data[fieldKey]"
      :type="fieldProperties.type"
      :field-properties="fieldProperties"
      :field-key="fieldKey"
      :unsaved-change="hasUnsavedChanges"
      :editor-id="editorId"
      :label-id="`field-label-${fieldKey}`"
      :instructions-id="`field-instructions-${fieldKey}`"
      @update:content="(newValue) => handleUpdatedContent(newValue)"
      @update:focus="focused = !focused"
      @show-c3po-menu="menu = true"
      @blur="performLanguageChecks"
    />
    <v-row
      class="mb-3 text-grey-darken-2"
      role="status"
      aria-live="polite"
      aria-atomic="true"
      :style="{ visibility: languageCheckInProgress ? 'visible' : 'hidden' }"
    >
      <v-progress-circular
        indeterminate
        color="primary"
        size="24"
        class="ma-0 v-col-1"
        aria-hidden="true"
      />
      <span>Taalcontroles uitvoeren ...</span>
    </v-row>
    <div class="px-10">
      <v-expansion-panels
        v-if="
          ignoredRuleCodes && !languageCheckInProgress && failedRules?.length
        "
        class="mb-12 rounded"
      >
        <v-expansion-panel
          v-for="failedRule in failedRules"
          :key="failedRule.rule_code"
          flat
        >
          <v-expansion-panel-title
            class="text-orange font-weight-bold"
            :class="
              failedRule.severity_level === 'warning'
                ? 'text-warning'
                : 'text-error'
            "
          >
            <span class="sr-only">
              {{
                failedRule.severity_level === 'warning'
                  ? 'Waarschuwing: '
                  : 'Fout: '
              }}
            </span>
            <v-icon
              :color="
                failedRule.severity_level === 'warning' ? 'warning' : 'error'
              "
              :icon="
                failedRule.severity_level === 'warning'
                  ? 'mdi-alert'
                  : 'mdi-alert-circle'
              "
              class="mr-4"
              aria-hidden="true"
            />
            {{ failedRule.title }}
          </v-expansion-panel-title>
          <v-expansion-panel-text>
            <span v-html="linkifyFeedback(failedRule.feedback_message)" />
            <v-row class="mt-6">
              <v-col v-if="failedRule.result?.suggestion">
                <v-label class="font-weight-bold mr-4">
                  Verbetervoorstel
                </v-label>
              </v-col>
              <v-spacer />
              <v-col class="align-content-end d-flex justify-end">
                <v-btn
                  v-if="failedRule.result?.suggestion"
                  color="success"
                  variant="tonal"
                  class="text-lowercase mr-4 justify-end"
                  :aria-label="`Verbetervoorstel accepteren voor: ${failedRule.title}`"
                  @click="insertSuggestion"
                >
                  <v-icon
                    icon="mdi-check-circle"
                    class="mr-2"
                    size="24"
                    aria-hidden="true"
                  />
                  <span class="btn-title">Accepteren</span>
                </v-btn>
                <v-btn
                  v-if="failedRule.severity_level !== 'fout'"
                  color="error"
                  variant="tonal"
                  class="text-lowercase btn-title"
                  :aria-label="`Taalregel negeren: ${failedRule.title}`"
                  @click="ignoreRule(failedRule.rule_code)"
                >
                  <v-icon
                    icon="mdi-close-circle"
                    class="mr-2"
                    size="24"
                    aria-hidden="true"
                  />
                  <span class="btn-title">Negeren</span>
                </v-btn>
              </v-col>
            </v-row>
            <v-row v-if="failedRule.result?.suggestion" class="mt-1">
              <v-col v-if="suggestion" cols="12">
                <div
                  class="pa-5 border rounded-lg"
                  aria-live="polite"
                  aria-atomic="true"
                >
                  {{ suggestion }}
                </div>
              </v-col>
            </v-row>
          </v-expansion-panel-text>
        </v-expansion-panel>
      </v-expansion-panels>
    </div>
  </div>
</template>

<script setup lang="ts">
import { FormFieldProperties } from '@/types/form'
import type { FormFieldValue } from '@/types/form'
import { useFormDataStore } from '@/store/form-data'

import FormFieldInput from './FormFieldInput.vue'
import { postC3poRequest } from '@/services/c3po'
import { LanguageRule } from '@/types/c3po'
import { linkifyFeedback } from '@/utils/feedback'

const dataStore = useFormDataStore()

const props = defineProps<{
  fieldProperties: FormFieldProperties
  fieldKey: string
  ruleSet: string
  fieldIndex?: number
  fieldTotal?: number
}>()

const hasUnsavedChanges = ref(false)
const handleUpdatedContent = (content: FormFieldValue) => {
  dataStore.data[props.fieldKey] = content
  dataStore.unsavedChanges = true
  hasUnsavedChanges.value = true
}

const ignoredRuleCodes = ref(new Set<string>())
const failedRules = ref<LanguageRule[] | null>(null)
const suggestion = computed(() => {
  const langLevelRule = failedRules.value?.find(
    (rule) => rule.rule_code === 'B1_LANGUAGE_LEVEL'
  )
  return langLevelRule?.result?.suggestion || null
})
const languageCheckInProgress = ref(false)
const performLanguageChecks = () => {
  if (props.fieldProperties.spellcheck !== true) {
    return
  }
  if (!hasUnsavedChanges.value) {
    return
  }
  let text = dataStore.data[props.fieldKey]
  if (typeof text === 'object') {
    text = JSON.stringify(text)
  }
  if (!text) {
    failedRules.value = null
    return
  }
  languageCheckInProgress.value = true
  postC3poRequest(text)
    .then((response) => {
      const ruleResults = response.data?.rules
      if (!ruleResults?.length) {
        failedRules.value = null
        return
      }
      failedRules.value =
        ruleResults.filter((rule: LanguageRule) => {
          const passed = rule.passed === false
          const ignored = ignoredRuleCodes.value.has(rule.rule_code)
          return passed && !ignored
        }) || null
      failedRules.value?.sort((a, b) => a.title.localeCompare(b.title))
    })
    .finally(() => {
      languageCheckInProgress.value = false
    })
}

const ignoreRule = (ruleCode: string) => {
  ignoredRuleCodes.value.add(ruleCode)
  if (failedRules.value) {
    failedRules.value = failedRules.value.filter(
      (rule) => rule.rule_code !== ruleCode
    )
  }
}

const insertSuggestion = () => {
  handleUpdatedContent(suggestion.value)
  ignoreRule('B1_LANGUAGE_LEVEL')
  performLanguageChecks()
}

const editorId = computed(() => `rich-text-editor-${props.fieldKey}`)

const focused = ref(false)
const menu = ref(false)

const positiveFeedbackWatcher = computed(() => dataStore.unsavedChanges)
watch(positiveFeedbackWatcher, (oldValue, newValue) => {
  // Going from unsaved to saved, should reset all the local unsavedChanges
  if (!!newValue && !oldValue) {
    hasUnsavedChanges.value = false
  }
})
</script>

<style scoped lang="scss">
.form-field-wrapper {
  width: 100%;
  padding: 0 0.75em 0 0.75em !important;
  :deep(.v-label) {
    font-weight: bold !important;
  }
}
.color-red {
  color: red;
}
.toolbar {
  display: flex;
  justify-content: space-between;
}
</style>

<style scoped lang="scss">
.rule-menu {
  div.v-overlay__content {
    border-radius: 10px !important;
    border: 1px solid rgb(200, 200, 200, 1);
  }
}

.top-right-block {
  display: flex;
  min-height: 35px !important;
  max-height: 35px !important;
}

.questionmark {
  min-width: 40px !important;
  max-width: 40px !important;
  min-height: inherit;
  max-height: 35px !important;
  border: 1px solid rgb(172, 172, 172);
  border-bottom-width: 0 !important;

  &.disabled {
    border-color: rgb(223, 223, 223) !important;
    border-bottom-width: 1px !important;
  }
}

.explainer-text {
  background-color: white;
  color: rgb(50, 50, 50);
  border: 1px solid rgb(172, 172, 172);
  border-bottom-width: 0;
  border-right-width: 0;

  &.disabled {
    border-color: rgb(223, 223, 223) !important;
  }
}

:deep(.v-expansion-panel__shadow) {
  box-shadow:
    0 0.3px 6px 0 rgba(0, 0, 0, 0.1),
    0 1px 2px 0 rgba(0, 0, 0, 0.1);
}
</style>
