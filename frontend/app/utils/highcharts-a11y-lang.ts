// Dutch Highcharts `lang.accessibility` strings.
//
// By default Highcharts emits its screen-reader scaffolding ("Line chart with
// N data points", "The chart has 1 X axis displaying ...", "Data ranges from
// X to Y") in English. On this Dutch-government WCAG site that scaffolding must
// match the page language, so we localize it here — mirroring the rid-publiek
// approach.
//
// These strings live in a TS module rather than locales/*.json on purpose: the
// `{...}` tokens below (e.g. {numPoints}, {names[0]}, {series.name}) are
// Highcharts accessibility placeholders, and vue-i18n would try to parse them
// as its own interpolation and break them.
//
// NOTE: we intentionally avoid Highcharts' {#eq}…{/eq} pluralization templating
// (known to render incorrectly, e.g. "puntpunten") and use plural-agnostic
// phrasing instead.

import type { Ref } from 'vue'

export interface ChartA11yLang {
  svgContainerLabel: string
  chartContainerLabel: string
  screenReaderSection: {
    afterRegionLabel: string
  }
  legend: {
    legendLabelNoTitle: string
    legendItem: string
  }
  axis: {
    xAxisDescriptionSingular: string
    yAxisDescriptionSingular: string
    rangeCategories: string
    rangeFromTo: string
  }
  chartTypes: {
    lineSingle: string
    lineMultiple: string
    columnSingle: string
    columnMultiple: string
  }
  series: {
    summary: {
      line: string
      column: string
    }
  }
}

const A11Y_LANG_NL: ChartA11yLang = {
  svgContainerLabel: 'Interactieve grafiek',
  chartContainerLabel: 'Grafiek.',
  screenReaderSection: {
    afterRegionLabel: 'Einde interactieve grafiek.',
  },
  legend: {
    legendLabelNoTitle: 'Toon of verberg de grafiek.',
    legendItem: 'Toon {itemName}.',
  },
  axis: {
    xAxisDescriptionSingular:
      'De grafiek heeft 1 horizontale as en toont {names[0]}. {ranges[0]}',
    yAxisDescriptionSingular:
      'De grafiek heeft 1 verticale as en toont {names[0]}. {ranges[0]}',
    rangeCategories: 'Databereik: {numCategories} categorieën.',
    rangeFromTo: 'Databereik van {rangeFrom} tot {rangeTo}.',
  },
  chartTypes: {
    lineSingle: 'Lijngrafiek met {numPoints} datapunten.',
    lineMultiple: 'Lijngrafiek met {numSeries} lijnen.',
    columnSingle: 'Staafgrafiek met {numPoints} staven.',
    columnMultiple: 'Staafgrafiek met {numSeries} dataseries.',
  },
  series: {
    summary: {
      line: '{series.name}, lijn {seriesNumber} van {chart.series.length} met {series.points.length} datapunten.',
      column:
        '{series.name}, staafgrafiek serie {seriesNumber} van {chart.series.length} met {series.points.length} staven.',
    },
  },
}

export function getHighchartsA11yLang(): ChartA11yLang {
  return A11Y_LANG_NL
}

// Apply the localized screen-reader scaffolding to Highcharts. `lang` is global
// in Highcharts; every chart on a page shares the same locale, so this is safe.
export function applyChartA11yLang(hc: {
  setOptions(options: unknown): void
}): void {
  hc.setOptions({ lang: { accessibility: getHighchartsA11yLang() } })
}

// The accessibility module sets a generic, identical container label on every
// chart (a known multi-chart Highcharts bug) and opens its info region with a
// generic "Chart" heading. This returns a callback that reasserts the chart's
// own title on both, so multiple charts on one page are distinctly named.
export function createChartLabeller(
  container: Ref<HTMLElement | null>,
  title: string
): () => void {
  return () => {
    const el = container.value
    if (!el) return
    el.setAttribute('aria-label', title)
    const heading = el.querySelector<HTMLElement>(
      '[id*="screen-reader-region-before"] h1, [id*="screen-reader-region-before"] h2, [id*="screen-reader-region-before"] h3, [id*="screen-reader-region-before"] h4'
    )
    if (heading) heading.textContent = title
  }
}
