<template>
  <div class="accordion__item">
    <div class="accordion__item__header">
      <h2 class="accordion__item__heading">
        <button
          type="button"
          class="accordion__item__header-trigger"
          :aria-expanded="expanded ? 'true' : 'false'"
          @click="toggleTab()"
        >
          <span
            :class="expanded ? 'accordion-arrow-up' : 'accordion-arrow-right'"
          ></span>
          {{ groupProps.keyLabel }}
        </button>
      </h2>
    </div>
    <div v-if="expanded">
      <div
        v-for="property in groupProps.properties"
        :key="property.key"
        class="accordion__item__content"
      >
        <div class="headpiece">
          <h3>
            {{ property.keyLabel }}
            <div class="float-right">
              <button
                type="button"
                class="question-mark"
                :aria-label="
                  t('getAlgorithmPropertyExplanation', {
                    field: property.keyLabel.toLowerCase(),
                  })
                "
                :aria-expanded="isKeyToggled(property.key) ? 'true' : 'false'"
                :aria-controls="'prop-desc-' + property.key"
                @click="toggleKey(property.key)"
              ></button>
            </div>
          </h3>
        </div>
        <div>
          <div
            v-if="isKeyToggled(property.key)"
            :id="'prop-desc-' + property.key"
            class="word-break"
          >
            <i>
              <ParseUrl :key="property.keyDescription">
                {{ property.keyDescription }}
              </ParseUrl>
            </i>
          </div>
          <div class="word-break">
            <ParseUrl :key="property.value || t('ontbreekt')">
              <ListifyString :text="property.value || t('ontbreekt')" />
            </ParseUrl>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { AlgorithmDisplay } from '~~/types/algoritme'
import { changeHash } from '~~/utils'

const { t } = useI18n()

const props = defineProps<{
  groupProps: AlgorithmDisplay
}>()

const expandedTab = useState<string | undefined>('expandedTab', () => undefined)

// Handle accordion
const resetScroll = async () => {
  const header = document.getElementById(`header-${props.groupProps.key}`)
  const storePosition = header?.getBoundingClientRect().y || 0
  await nextTick()
  if (header) window.scrollTo(0, header.offsetTop - storePosition)
}

const toggleTab = () => {
  if (expandedTab.value === props.groupProps.key) {
    expandedTab.value = undefined
  } else {
    expandedTab.value = props.groupProps.key
  }
  changeHash(expandedTab.value)
  resetScroll()
}

const expanded = ref(true)
watch(
  () => expandedTab.value,
  () => {
    expanded.value = expandedTab.value === props.groupProps.key
  }
)
onMounted(() => {
  expanded.value = expandedTab.value === props.groupProps.key
})

// expanded = computed(() => expandedTab.value === props.groupProps.key)

const keyToggles = ref<string[]>([])
const toggleKey = (key: string) => {
  if (keyToggles.value.includes(key)) {
    keyToggles.value = keyToggles.value.filter((e: any) => e !== key)
  } else {
    keyToggles.value.push(key)
  }
}
const isKeyToggled = (key: string) => keyToggles.value.includes(key)
</script>

<style scoped langs="scss">
.accordion__item__header {
  cursor: pointer;
}
.word-break {
  word-break: break-word;
}
.question-mark {
  padding-left: 0;
  padding-top: 0;
  padding-bottom: 0;
  margin: 0;
  border: 0;
  background-color: transparent;
  color: inherit;
  font: inherit;
  line-height: normal;
}
.question-mark::before {
  content: '';
  display: inline-block;
}

/* The KOOP stylesheet already ships full button resets for this class; only the
   line-height needs pinning, since the UA sheet overrides it on <button>. */
.accordion__item__header-trigger {
  line-height: inherit;
}
h3 {
  font-size: 1.125em !important;
}
.accordion__item__heading {
  font-size: 1em !important;
}
.headpiece {
  width: 15em;
}
.float-right {
  float: right;
}
</style>
