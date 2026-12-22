// Color constants for dashboard visualizations rendered via JS libraries
// (e.g. Highcharts), where SCSS variables are not reachable.
// Kept in sync with values in app/assets/styles/_colors.scss.

export const BRAND_BLUE = '#154273' // $primary-darker
export const PRIMARY_BLUE = '#007bc7' // $primary — second trend line
export const ACCENT_ORANGE = '#e17000' // distinct third trend line (rijkshuisstijl oranje)
// Light end of the treemap scale. Kept dark enough that the uniform white block labels
// clear WCAG AA (white-on-this ≈ 5.3:1); the scale runs from here to BRAND_BLUE.
export const TREEMAP_MIN = '#3f6f9f'
export const WHITE = '#ffffff' // $white
export const GRID_LINE = 'rgba(21, 66, 115, 0.4)'
