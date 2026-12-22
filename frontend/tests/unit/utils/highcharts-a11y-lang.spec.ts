import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import {
  applyChartA11yLang,
  createChartLabeller,
  getHighchartsA11yLang,
} from '../../../app/utils/highcharts-a11y-lang'

describe('Highcharts accessibility language', () => {
  it('sets the Dutch strings as the global accessibility language', () => {
    const setOptions = vi.fn()
    applyChartA11yLang({ setOptions })
    expect(setOptions).toHaveBeenCalledWith({
      lang: { accessibility: getHighchartsA11yLang() },
    })
    expect(getHighchartsA11yLang().svgContainerLabel).toBe(
      'Interactieve grafiek'
    )
  })

  it('keeps the Highcharts placeholders intact', () => {
    const lang = getHighchartsA11yLang()
    expect(lang.chartTypes.lineSingle).toContain('{numPoints}')
    expect(lang.axis.xAxisDescriptionSingular).toContain('{names[0]}')
  })
})

describe('createChartLabeller', () => {
  it("names the container and the screen-reader heading after the chart's title", () => {
    const el = document.createElement('div')
    el.innerHTML =
      '<div id="highcharts-screen-reader-region-before-0"><h3>Chart</h3></div>'
    createChartLabeller(ref(el), 'Aantal algoritmes per maand')()
    expect(el.getAttribute('aria-label')).toBe('Aantal algoritmes per maand')
    expect(el.querySelector('h3')?.textContent).toBe(
      'Aantal algoritmes per maand'
    )
  })

  it('still names the container when there is no heading yet', () => {
    const el = document.createElement('div')
    createChartLabeller(ref(el), 'Status')()
    expect(el.getAttribute('aria-label')).toBe('Status')
  })

  it('does nothing before the container is mounted', () => {
    expect(() => createChartLabeller(ref(null), 'Status')()).not.toThrow()
  })
})
