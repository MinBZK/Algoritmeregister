<template>
  <div
    ref="containerRef"
    class="highcharts-figure"
    tabindex="0"
    :aria-label="title"
  />
</template>

<script setup lang="ts">
import type { PublicationCategoriesCount } from '@/types/dashboard'
import { BRAND_BLUE, GRID_LINE } from '@/utils/dashboard-colors'
import {
  applyChartA11yLang,
  createChartLabeller,
} from '@/utils/highcharts-a11y-lang'

const props = defineProps<{
  data: PublicationCategoriesCount[]
  title: string
  xAxisLabel: string
  yAxisLabel: string
}>()

const { t } = useI18n()
const localePath = useLocalePath()
const containerRef = ref<HTMLElement | null>(null)

onMounted(async () => {
  if (!containerRef.value) return

  const Highcharts = (await import('highcharts/esm/highcharts.js')).default
  await import('highcharts/esm/modules/accessibility.js')

  applyChartA11yLang(Highcharts)

  const categories = props.data.map((d) => d.category)
  const values = props.data.map((d) => d.count)

  // The a11y module overwrites the container label/heading after the chart's own
  // render hook, so reassert this chart's title on the next frame.
  const applyContainerLabel = createChartLabeller(containerRef, props.title)

  Highcharts.chart(containerRef.value, {
    chart: {
      type: 'column',
      height: 450,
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
      // Single-series column chart: in the default 'normal' mode up/down move
      // between series (of which there is one) and only left/right step through
      // the bars, so keyboard users get stuck on the first bar and Enter always
      // activates that category. 'serialize' makes every arrow key step through
      // all bars, so each publicatiecategorie is reachable and activatable.
      keyboardNavigation: {
        seriesNavigation: { mode: 'serialize' },
      },
      // The chart title is announced via the info-region heading (set in
      // applyContainerLabel); no separate description, to avoid repeating it.
      point: {
        // Each bar links to the pre-filtered overview, so announce the action
        // (reusing the table's string) instead of a bare value. This doubles as
        // the accessible name for keyboard activation.
        descriptionFormatter: (point) =>
          point.y
            ? t(
                'dashboard.viewAlgorithmsForCategory',
                { count: point.y, category: point.category },
                point.y ?? 0
              )
            : `${point.category}: ${point.y} ${props.yAxisLabel}`,
      },
    },
    xAxis: {
      categories,
      title: { text: props.xAxisLabel },
    },
    yAxis: {
      min: 0,
      allowDecimals: false,
      title: { text: props.yAxisLabel },
      gridLineColor: GRID_LINE,
      gridLineWidth: 1,
    },
    legend: { enabled: true, verticalAlign: 'bottom', symbolRadius: 0 },
    credits: { enabled: false },
    tooltip: {
      headerFormat: '<b>{point.key}</b><br/>',
      pointFormat: `{point.y} ${props.yAxisLabel}`,
    },
    plotOptions: {
      column: {
        cursor: 'pointer',
        dataLabels: { enabled: true },
        borderRadius: 0,
        point: {
          events: {
            // Click / keyboard-activate a bar → the overview pre-filtered on
            // this publicatiecategorie, mirroring the category table link. The
            // a11y module makes points focusable and fires this on Enter/Space.
            click() {
              if (!this.y) return
              navigateTo(
                localePath('algoritme') +
                  '?publicationcategory=' +
                  encodeURIComponent(this.category as string)
              )
            },
          },
        },
      },
    },
    series: [
      {
        type: 'column',
        name: props.yAxisLabel,
        data: values,
        color: BRAND_BLUE,
      },
    ],
  } as Highcharts.Options)
})
</script>

<style scoped lang="scss">
.highcharts-figure {
  width: 100%;
  margin-top: 10px;
}

// The Highcharts accessibility module marks the visual SVG (axes, gridlines,
// bars) with aria-hidden="true" so screen readers use the data-table fallback
// instead. A global design-system rule
// `[aria-hidden="true"] { display: none !important }` would otherwise blank
// those parts of the chart. Restore rendering for the chart's own SVG —
// aria-hidden still keeps it out of the accessibility tree, as intended.
.highcharts-figure :deep(svg [aria-hidden='true']) {
  display: revert !important;
}
</style>
