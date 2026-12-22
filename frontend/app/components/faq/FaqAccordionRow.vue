<template>
  <div :id="question.anchor">
    <h3 class="question-heading">
      <button
        type="button"
        class="question-header"
        :aria-expanded="expanded ? 'true' : 'false'"
        @click="toggleQuestion()"
      >
        <img
          v-if="expanded"
          src="@/assets/images/icons/icon-dart-top.svg"
          class="img"
          alt="Pijl omhoog, vraag is uitgeklapt"
        />
        <img
          v-else
          src="@/assets/images/icons/icon-dart-down.svg"
          alt="Pijl omlaag, vraag is ingeklapt"
          class="img"
        />
        <span class="question">
          {{ question.question }}
        </span>
      </button>
    </h3>
    <template v-if="expanded">
      <div
        v-internal-links
        class="word-break answer"
        v-html="question.answer"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import type { FooterFaqQuestion } from '@/types/footer'

const props = defineProps<{
  question: FooterFaqQuestion
}>()

const expandedTab = useState<string | undefined>(
  'expandedTabFaq',
  () => undefined
)

const toggleQuestion = () => {
  expandedTab.value = expanded.value ? undefined : props.question.anchor
}

const expanded = computed(() => expandedTab.value === props.question.anchor)
</script>

<style scoped langs="scss">
.question-heading {
  font-size: 1em !important;
  margin: 0 !important;
}

.question {
  padding-left: 1em;
}

.answer {
  padding: 1em 1em 0 1em;
}

.question-header {
  padding: 1em 0 1em 1em;
  display: flex;
  align-items: center;
  width: 100%;
  margin: 0;
  border: 0;
  border-bottom: 1px solid #f3f3f3;
  background-color: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.img {
  width: 12px;
  aspect-ratio: 11/7;
}
</style>
