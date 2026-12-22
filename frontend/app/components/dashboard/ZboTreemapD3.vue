<template>
  <div
    ref="containerRef"
    :class="[
      'treemap-container',
      containerWidth <= 900 ? 'treemap-sm' : 'treemap-lg',
    ]"
  >
    <p class="sr-only">{{ t('dashboard.zboTreemapLabel') }}</p>
    <div
      v-for="cell in treemapCells"
      :key="cell.org_id"
      class="treemap-cell"
      :style="{
        left: cell.x0 + 'px',
        top: cell.y0 + 'px',
        width: cell.width + 'px',
        height: cell.height + 'px',
        backgroundColor: cellColor(cell.count),
      }"
    >
      <NuxtLink
        :to="localePath('/organisatie/' + cell.org_id)"
        class="cell-link"
        :aria-label="cellDescription(cell)"
        tabindex="0"
      >
        <span
          v-if="cell.width >= 60 && cell.height >= 30"
          class="cell-name"
          :class="nameClampClass(cell.height, cell.width)"
          :lang="locale"
          >{{ cell.name ?? cell.org_id }}</span
        >
        <span v-if="cell.width >= 40 && cell.height >= 20" class="cell-count">{{
          cell.count
        }}</span>
      </NuxtLink>
    </div>
  </div>
</template>

<script setup lang="ts">
import { treemap, hierarchy } from 'd3-hierarchy'
import type { ZboCount } from '@/types/dashboard'
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'
import { sizeBucket } from './zboTreemapOverlay'

const props = defineProps<{ data: ZboCount[] }>()
const { t, locale } = useI18n()
const localePath = useLocalePath()

const treemapHeight = computed(() => (containerWidth.value <= 900 ? 320 : 450))

interface TreemapCell extends ZboCount {
  x0: number
  y0: number
  width: number
  height: number
}

const containerRef = ref<HTMLElement | null>(null)
const containerWidth = ref(800)

onMounted(() => {
  if (!containerRef.value) return

  const ro = new ResizeObserver(([entry]) => {
    if (!entry) return
    containerWidth.value = Math.floor(entry.contentRect.width)
  })
  ro.observe(containerRef.value)

  onUnmounted(() => ro.disconnect())
})

const treemapCells = computed<TreemapCell[]>(() => {
  if (!props.data.length || containerWidth.value === 0) return []

  const root = hierarchy<any>({ name: 'root', children: props.data })
    .sum((d) => d.count ?? 0)
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0))

  treemap<any>()
    .size([containerWidth.value, treemapHeight.value])
    .padding(2)
    .round(true)(root)

  return root.leaves().map((leaf: any) => ({
    name: leaf.data.name,
    org_id: leaf.data.org_id,
    count: leaf.data.count,
    x0: leaf.x0,
    y0: leaf.y0,
    width: leaf.x1 - leaf.x0,
    height: leaf.y1 - leaf.y0,
  }))
})

const maxCount = computed(() => Math.max(...props.data.map((d) => d.count), 1))

// Sequential fill from a mid-dark blue (low count) to navy (max count). The light end
// is kept dark enough that the uniform white labels clear WCAG AA (≥4.5:1) on every
// cell; block size already encodes the count, so the tighter colour range costs nothing.
function cellColor(count: number): string {
  const ratio = count / maxCount.value
  const r = Math.round(63 - ratio * (63 - 21))
  const g = Math.round(111 - ratio * (111 - 66))
  const b = Math.round(159 - ratio * (159 - 115))
  return `rgb(${r},${g},${b})`
}

function nameClampClass(height: number, width: number): string {
  const byHeight = sizeBucket(height, 50, 80)
  const byWidth = sizeBucket(width, 80, 130)
  return `clamp-${Math.min(byHeight, byWidth)}`
}

function cellDescription(cell: TreemapCell): string {
  return unescapeI18nParam(
    t('dashboard.zboTreemapCellLabel', {
      name: cell.name ?? cell.org_id,
      count: cell.count,
    })
  )
}
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;

.treemap-container {
  position: relative;
  width: 100%;
  margin-top: 10px;
  overflow: hidden;

  &.treemap-lg {
    height: 450px;
  }

  &.treemap-sm {
    height: 320px;
  }
}

.treemap-cell {
  position: absolute;
  box-sizing: border-box;
  border: 2px solid white;
  overflow: hidden;
}

.cell-link {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: flex-start;
  width: 100%;
  height: 100%;
  text-decoration: none;
  font-size: 0.8rem;
  padding: 4px;
  text-align: left;
  overflow: hidden;

  &:hover,
  &:focus-visible {
    outline: 2px solid colors.$white;
    outline-offset: -3px;
    background-color: rgba(255, 255, 255, 0.2);
  }
}

.cell-name {
  font-weight: bold;
  line-height: 1.2;
  color: colors.$white;
  -webkit-text-stroke: 0.3px colors.$black;
  paint-order: stroke fill;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  overflow: hidden;
  width: 100%;
  overflow-wrap: break-word;
  word-break: normal;
  hyphens: auto;

  &.clamp-1 {
    -webkit-line-clamp: 1;
    line-clamp: 1;
  }

  &.clamp-2 {
    -webkit-line-clamp: 2;
    line-clamp: 2;
  }

  &.clamp-3 {
    -webkit-line-clamp: 3;
    line-clamp: 3;
  }
}

.cell-count {
  font-size: 0.9rem;
  color: colors.$white;
  -webkit-text-stroke: 0.3px colors.$black;
  paint-order: stroke fill;
  flex-shrink: 0;
}
</style>
