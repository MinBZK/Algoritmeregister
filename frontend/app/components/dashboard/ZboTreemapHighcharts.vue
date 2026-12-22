<template>
  <div
    ref="containerRef"
    class="highcharts-figure"
    tabindex="0"
    :aria-label="t('dashboard.zboTreemapLabel')"
  />
</template>

<script setup lang="ts">
import type { ZboCount } from '@/types/dashboard'
import { BRAND_BLUE, TREEMAP_MIN } from '@/utils/dashboard-colors'
import { buildOverlayLabel } from './zboTreemapOverlay'

const props = defineProps<{ data: ZboCount[] }>()
const { t } = useI18n()
const localePath = useLocalePath()
const router = useRouter()

const containerRef = ref<HTMLElement | null>(null)

function renderOverlayLabels(chart: any) {
  const renderTarget = chart?.renderTo as HTMLElement | undefined
  if (!renderTarget) return
  renderTarget.style.position = 'relative'

  renderTarget
    .querySelectorAll('.treemap-overlay-label')
    .forEach((el) => el.remove())

  const series = chart.series?.[0]
  if (!series?.points?.length) return

  for (const point of series.points as any[]) {
    const label = buildOverlayLabel(chart, point)
    if (label) {
      renderTarget.appendChild(label)
    }
  }
}

onMounted(async () => {
  if (!containerRef.value) return

  const Highcharts = (await import('highcharts/esm/highcharts.js')).default
  await import('highcharts/esm/modules/heatmap.js')
  await import('highcharts/esm/modules/treemap.js')
  await import('highcharts/esm/modules/accessibility.js')

  const chart = Highcharts.chart(containerRef.value, {
    chart: {
      type: 'treemap',
      height: 450,
      animation: false,
      style: { fontFamily: 'inherit' },
      events: {
        load() {
          renderOverlayLabels(this)
        },
        render() {
          renderOverlayLabels(this)
        },
      },
    },
    title: { text: undefined },
    accessibility: {
      enabled: true,
      description: t('dashboard.zboTreemapLabel'),
      // keyboardNavigation: {
      //   enabled: true,
      //   order: ['series'],
      // },
      point: {
        valueDescriptionFormat: '{point.name}: {point.value} algoritmen',
      },
    },
    tooltip: {
      enabled: false,
      useHTML: true,
    },
    colorAxis: {
      minColor: TREEMAP_MIN,
      maxColor: BRAND_BLUE,
    },
    series: [
      {
        type: 'treemap',
        layoutAlgorithm: 'squarified',
        colorKey: 'colorValue',
        animation: false,
        data: props.data.map((d) => ({
          name: d.name ?? d.org_id,
          value: d.count,
          custom: { org_id: d.org_id },
          colorValue: d.count,
          accessibility: {
            description: `${d.name ?? d.org_id}: ${d.count} algoritmen`,
          },
        })),
        dataLabels: {
          enabled: false,
        },
        point: {
          events: {
            click() {
              const point = this as any
              router.push(localePath('/organisatie/' + point.custom?.org_id))
            },
          },
        },
        tooltip: {
          pointFormatter() {
            const point = this as any
            return `<b>${point.name}</b><br/>${point.value} ${t('dashboard.algorithmsUnit')}`
          },
        },
        cursor: 'pointer',
      },
    ],
    legend: { enabled: false },
    credits: { enabled: false },
  } as Highcharts.Options)

  const redrawLabels = () => {
    chart.reflow()
    renderOverlayLabels(chart)
  }

  requestAnimationFrame(() => {
    requestAnimationFrame(redrawLabels)
  })
  setTimeout(redrawLabels, 200)
})
</script>

<style scoped lang="scss">
.highcharts-figure {
  width: 100%;
  margin-top: 10px;
  position: relative;
  overflow: hidden;
}

:deep(.treemap-overlay-label) {
  display: flex !important;
  position: absolute !important;
  z-index: 20 !important;
  pointer-events: none !important;
}

:deep(.highcharts-point) {
  stroke: white;
  stroke-width: 2;
}
</style>
