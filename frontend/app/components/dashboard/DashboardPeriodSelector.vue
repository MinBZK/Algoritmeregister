<template>
  <div class="period-selector" role="group" :aria-label="t('dashboard.period')">
    <p class="period-readout" aria-hidden="true">
      <span class="period-readout__label">{{ t('dashboard.period') }}:</span>
      {{ fromLabel }} — {{ toLabel }}
    </p>

    <div class="slider">
      <div class="slider__track" />
      <!-- Positioned with SVG attributes instead of an inline style
           attribute, which the CSP (style-src-attr) blocks. -->
      <svg class="slider__range" role="presentation" focusable="false">
        <rect
          :x="`${fromPercent}%`"
          :width="`${Math.max(0, toPercent - fromPercent)}%`"
          height="100%"
          rx="2"
        />
      </svg>
      <input
        type="range"
        class="slider__input"
        :min="0"
        :max="max"
        :value="fromIndex"
        :aria-label="t('dashboard.periodFrom')"
        :aria-valuetext="fromLabel"
        @input="onFromInput"
      />
      <input
        type="range"
        class="slider__input"
        :min="0"
        :max="max"
        :value="toIndex"
        :aria-label="t('dashboard.periodTo')"
        :aria-valuetext="toLabel"
        @input="onToInput"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { MonthRange } from '@/types/dashboard'
import { formatMonthLabel } from '@/utils/format-month'

// `months` is the full set of available month ids ("m-yyyy"), ascending.
const props = defineProps<{
  months: string[]
  modelValue: MonthRange
}>()

const emit = defineEmits<{
  'update:modelValue': [value: MonthRange]
}>()

const { t } = useI18n()

const max = computed(() => Math.max(0, props.months.length - 1))

const fromIndex = computed(() => {
  const i = props.months.indexOf(props.modelValue.from)
  return i === -1 ? 0 : i
})
const toIndex = computed(() => {
  const i = props.months.indexOf(props.modelValue.to)
  return i === -1 ? max.value : i
})

const fromLabel = computed(() =>
  formatMonthLabel(props.months[fromIndex.value] ?? '', t)
)
const toLabel = computed(() =>
  formatMonthLabel(props.months[toIndex.value] ?? '', t)
)

// Position the coloured selected range between the two thumbs along the track.
const fromPercent = computed(() =>
  max.value ? (fromIndex.value / max.value) * 100 : 0
)
const toPercent = computed(() =>
  max.value ? (toIndex.value / max.value) * 100 : 100
)

const emitRange = (fromIdx: number, toIdx: number) => {
  emit('update:modelValue', {
    from: props.months[fromIdx]!,
    to: props.months[toIdx]!,
  })
}

// Keep from <= to: the lower handle cannot pass the upper one and vice versa.
const onFromInput = (event: Event) => {
  const next = Math.min(
    Number((event.target as HTMLInputElement).value),
    toIndex.value
  )
  emitRange(next, toIndex.value)
}

const onToInput = (event: Event) => {
  const next = Math.max(
    Number((event.target as HTMLInputElement).value),
    fromIndex.value
  )
  emitRange(fromIndex.value, next)
}
</script>

<style scoped lang="scss">
$brand: #154273;

.period-selector {
  margin: 16px 0 28px;
  max-width: 480px;
}

.period-readout {
  margin: 0 0 8px;
  font-size: 14px;

  &__label {
    font-weight: bold;
  }
}

// Two range inputs share one track. The inputs themselves ignore pointer events
// so clicks fall through to whichever thumb is under the cursor; only the thumbs
// are interactive. This lets both handles be dragged (mouse) and the inputs stay
// keyboard-operable (arrow keys), each announced via its aria-label/valuetext.
.slider {
  position: relative;
  height: 28px;
}

.slider__track,
.slider__range {
  position: absolute;
  top: 50%;
  height: 4px;
  border-radius: 2px;
  transform: translateY(-50%);
}

.slider__track {
  left: 0;
  right: 0;
  background-color: rgba(21, 66, 115, 0.25);
}

.slider__range {
  left: 0;
  width: 100%;
  overflow: visible;

  rect {
    fill: $brand;
  }
}

.slider__input {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 28px;
  margin: 0;
  background: none;
  pointer-events: none;
  -webkit-appearance: none;
  appearance: none;

  &:focus-visible::-webkit-slider-thumb {
    outline: 2px solid #000;
    outline-offset: 1px;
  }
  &:focus-visible::-moz-range-thumb {
    outline: 2px solid #000;
    outline-offset: 1px;
  }

  &::-webkit-slider-thumb {
    pointer-events: auto;
    -webkit-appearance: none;
    appearance: none;
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background-color: #fff;
    border: 2px solid $brand;
    cursor: pointer;
  }

  &::-moz-range-thumb {
    pointer-events: auto;
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background-color: #fff;
    border: 2px solid $brand;
    cursor: pointer;
  }
}
</style>
