// Pure DOM/label-building logic for ZboTreemapHighcharts.vue's overlay labels,
// split out of the component so it's independently testable -- `<script setup>`
// can't carry named exports, so this can't live in the .vue file itself.
import { WHITE } from '@/utils/dashboard-colors'

// How many lines a tile of this pixel size can carry: 1 (smallest) to 3.
export function sizeBucket(
  value: number,
  smallMax: number,
  mediumMax: number
): number {
  if (value < smallMax) return 1
  if (value < mediumMax) return 2
  return 3
}

// Number of text lines the label's name may wrap to before truncating, given the
// tile's pixel size and whether a count line is also being shown below it.
export function computeLineClamp(
  width: number,
  height: number,
  showCount: boolean
): number {
  const byHeight = sizeBucket(height, 50, 80)
  const byWidth = sizeBucket(width, 80, 130)
  return Math.max(1, Math.min(byHeight, byWidth) - (showCount ? 1 : 0))
}

// One overlay `<div>` for a treemap tile, or `null` if the tile is too small to
// carry a readable label (Highcharts' own dataLabels are disabled; this overlay
// is the only label these tiles get).
export function buildOverlayLabel(chart: any, point: any): HTMLElement | null {
  const shape = point.shapeArgs
  if (!shape || !point.name) return null

  const width = Number(shape.width ?? 0)
  const height = Number(shape.height ?? 0)
  if (width < 50 || height < 18) return null

  const labelTop = chart.plotTop + shape.y + 6
  const chartBottom = chart.plotTop + chart.plotHeight
  const visibleHeight = chartBottom - labelTop - 6
  if (visibleHeight < 20) return null

  const label = document.createElement('div')
  label.className = 'treemap-overlay-label'
  label.style.position = 'absolute'
  label.style.left = `${Math.round(chart.plotLeft + shape.x + 6)}px`
  label.style.top = `${Math.round(labelTop)}px`
  label.style.width = `${Math.max(0, Math.round(width - 12))}px`
  label.style.maxHeight = `${Math.max(0, Math.min(Math.round(height - 12), Math.round(visibleHeight)))}px`
  label.style.fontSize = '11px'
  label.style.fontWeight = '700'
  label.style.lineHeight = '1.2'
  label.style.color = WHITE
  label.style.textShadow = '0 1px 2px rgba(0, 0, 0, 0.6)'
  label.style.pointerEvents = 'none'
  label.style.zIndex = '7'
  label.style.overflow = 'hidden'
  label.style.display = 'flex'
  label.style.flexDirection = 'column'
  label.style.alignItems = 'flex-start'
  label.style.justifyContent = 'flex-start'
  label.style.textAlign = 'left'

  const showCount = height >= 40
  const clamp = computeLineClamp(width, height, showCount)

  const nameEl = document.createElement('span')
  nameEl.textContent = String(point.name)
  nameEl.style.display = '-webkit-box'
  ;(nameEl.style as any).webkitLineClamp = String(clamp)
  ;(nameEl.style as any).webkitBoxOrient = 'vertical'
  nameEl.style.overflow = 'hidden'
  nameEl.style.width = '100%'
  nameEl.style.wordBreak = 'break-word'
  label.appendChild(nameEl)

  if (showCount) {
    const countEl = document.createElement('span')
    countEl.textContent = String(point.value)
    countEl.style.flexShrink = '0'
    countEl.style.marginTop = '2px'
    countEl.style.fontSize = '12px'
    label.appendChild(countEl)
  }

  return label
}
