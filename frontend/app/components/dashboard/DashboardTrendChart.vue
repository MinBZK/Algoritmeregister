<template>
  <div
    ref="containerRef"
    class="highcharts-figure"
    tabindex="0"
    :aria-label="title"
  />
</template>

<script setup lang="ts">
import type Highcharts from 'highcharts'
import type { TrendSeries } from '@/types/dashboard'
import { BRAND_BLUE, GRID_LINE } from '@/utils/dashboard-colors'
import { formatMonthLabel } from '@/utils/format-month'
import {
  applyChartA11yLang,
  createChartLabeller,
} from '@/utils/highcharts-a11y-lang'

// `series` holds one or more lines, each already sliced to the period window
// chosen via the period selector; the chart re-renders whenever that window
// changes. All series share the same monthly axis, so the first series drives
// the category labels.
const props = withDefaults(
  defineProps<{
    series: TrendSeries[]
    title: string
    xAxisLabel: string
    yAxisLabel: string
    // Chart height in px; smaller for the compact side-by-side status charts.
    height?: number
  }>(),
  { height: 450 }
)

const { t } = useI18n()
const containerRef = ref<HTMLElement | null>(null)

let HighchartsLib: typeof Highcharts | null = null
let chart: Highcharts.Chart | null = null

const renderChart = () => {
  if (!containerRef.value || !HighchartsLib) return

  const categories = (props.series[0]?.data ?? []).map((d) =>
    formatMonthLabel(d.date, t)
  )

  // The a11y module overwrites the container label/heading after the chart's own
  // render hook, so reassert this chart's title on the next frame.
  const applyContainerLabel = createChartLabeller(containerRef, props.title)

  // Recreate from scratch on data changes (period selection) so the category
  // axis and series stay in sync.
  chart?.destroy()
  chart = HighchartsLib.chart(containerRef.value, {
    chart: {
      type: 'line',
      height: props.height,
      animation: false,
      style: { fontFamily: 'inherit' },
      backgroundColor: 'rgb(229, 241, 249)',
      events: {
        render() {
          requestAnimationFrame(applyContainerLabel)
          this.container.querySelector('desc')?.remove()
        },
      },
    },
    title: { text: undefined },
    accessibility: {
      enabled: true,
      // The chart title is announced via the info-region heading (set in
      // applyContainerLabel); no separate description, to avoid repeating it.
      point: {
        // Lead with the series name so screen-reader users can tell the lines
        // apart when several are shown.
        valueDescriptionFormat: `{series.name}, {xDescription}: {value} ${props.yAxisLabel}`,
      },
    },
    xAxis: {
      categories,
      title: { text: props.xAxisLabel },
    },
    yAxis: {
      // Auto-scale (no forced 0 baseline) so the month-to-month trend is
      // visible even when cumulative counts change little; counts are integers.
      allowDecimals: false,
      title: { text: props.yAxisLabel },
      gridLineColor: GRID_LINE,
      gridLineWidth: 1,
    },
    legend: { enabled: true, verticalAlign: 'bottom', symbolRadius: 0 },
    credits: { enabled: false },
    tooltip: {
      // With several lines, name each series so the shared tooltip stays clear.
      shared: props.series.length > 1,
      useHTML: true,
      headerFormat: '<b>{point.key}</b><br/>',
      pointFormat:
        '<span class="hc-tooltip-row">' +
        '<span class="hc-tooltip-label">{series.name}:</span>' +
        '<b class="hc-tooltip-value">{point.y}</b>' +
        '</span>',
    },
    series: props.series.map((s, i) => ({
      type: 'line',
      name: s.name,
      data: s.data.map((d) => d.count),
      color: s.color ?? (i === 0 ? BRAND_BLUE : undefined),
      lineWidth: 3,
      marker: { enabled: true, radius: 4 },
    })),
  } as Highcharts.Options)
}

onMounted(async () => {
  HighchartsLib = (await import('highcharts/esm/highcharts.js')).default
  await import('highcharts/esm/modules/accessibility.js')

  applyChartA11yLang(HighchartsLib)
  renderChart()
})

// Re-render only when the data content actually changes (e.g. period
// selection). The parent passes freshly sliced arrays on every render, so
// watching a content signature across all series avoids needless rebuilds on
// unrelated updates.
const seriesSignature = (s: TrendSeries): string => {
  const points = s.data.map((d) => `${d.date}:${d.count}`).join('|')
  return `${s.name}#${points}`
}

watch(() => props.series.map(seriesSignature).join('||'), renderChart)

onBeforeUnmount(() => {
  chart?.destroy()
  chart = null
})
</script>

<style scoped lang="scss">
.highcharts-figure {
  width: 100%;
  margin-top: 10px;
}

// The Highcharts accessibility module marks the visual SVG (axes, gridlines,
// the line) with aria-hidden="true" so screen readers use the data-table
// fallback instead. A global design-system rule
// `[aria-hidden="true"] { display: none !important }` would otherwise blank
// those parts of the chart, leaving only the data-point markers. Restore
// rendering for the chart's own SVG — aria-hidden still keeps it out of the
// accessibility tree, which is the intended behaviour.
.highcharts-figure :deep(svg [aria-hidden='true']) {
  display: revert !important;
}

.highcharts-figure :deep(.highcharts-tooltip-container [aria-hidden='true']),
.highcharts-figure :deep(.highcharts-tooltip[aria-hidden='true']) {
  display: revert !important;
}

.highcharts-figure :deep(.hc-tooltip-row) {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.highcharts-figure :deep(.hc-tooltip-value) {
  text-align: right;
  white-space: nowrap;
}
</style>
