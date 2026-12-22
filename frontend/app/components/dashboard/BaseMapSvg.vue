<template>
  <div>
    <template v-if="!compact">
      <br />
      <button class="button-table base-map-button" @click="toggleView">
        {{ buttonName }}
      </button>
      <div aria-live="polite" class="sr-only">{{ liveMessage }}</div>
      <br />
      <br />
      <dashboard-map-table
        v-if="showDatatable"
        :data="mapData"
        :organisation-type="organisationType"
      />
      <br />
    </template>
    <div
      :class="[
        compact ? 'content-map-compact' : 'content-map',
        { 'is-hidden': showDatatable },
      ]"
    >
      <div v-if="!compact" class="column-35 float-left">
        <dashboard-tool-tip-map-svg
          v-if="isLargeScreen"
          :tooltip-data="tooltipData"
          :organisation-type="organisationType"
        />
        <br />
        <dashboard-legend-table
          :data="legendData"
          :legend-id="organisationType + '-legenda'"
        />
      </div>
      <div :class="compact ? 'column-full' : 'column-65 float-right'">
        <div
          :class="[
            'svg-container',
            {
              transform: organisationType !== 'environmentalService',
              'transfor-environservice':
                organisationType === 'environmentalService',
            },
          ]"
        >
          <svg :id="svgId"></svg>
          <div
            v-if="!compact"
            :id="'ttcontainer-' + organisationType"
            class="tooltip-container"
          ></div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { GeoPath, GeoPermissibleObjects } from 'd3-geo'
import { geoIdentity, geoPath } from 'd3-geo'
import type { BaseType, Selection } from 'd3-selection'
import { select } from 'd3-selection'

// Optimized D3 imports - only import what we need
import type {
  DataObject,
  DocumentCount,
  GeoJson,
  ToolTipData,
} from '@/services/aggregates'
import {
  countMapOrganisations,
  isGroupedMapType,
  OrganisationTypes,
  resolveOrgName,
  resolveOrgPageUrl,
  tooltipOffsets,
} from '@/services/aggregates'
import dashboardService from '@/services/dashboard'
import { loadGeoJson } from '@/utils/geojson'
import { useGeotopLegendData } from '@/utils/legendData'

const props = withDefaults(
  defineProps<{
    organisationType?: string
    geojsonFile?: string
    mapLabel?: string
    initialData?: DocumentCount[]
    compact?: boolean
  }>(),
  {
    organisationType: '',
    geojsonFile: '',
    mapLabel: '',
    initialData: () => [],
    compact: false,
  }
)

const { t } = useI18n()
const isClient = typeof window !== 'undefined'

const emit = defineEmits(['numberOfOrganisations', 'map-loaded'])
const svgId = computed(
  () =>
    `${props.compact ? 'compact' : 'dashboard'}-organisationmap-${props.organisationType}`
)
const showDatatable = ref<boolean>(true)
const legendData = useGeotopLegendData()
const mapData = ref<DocumentCount[]>([...props.initialData])
watch(
  () => props.initialData,
  (newData) => {
    if (newData) {
      mapData.value = [...newData]
    }
  },
  { immediate: true }
)
const tooltipData = ref<ToolTipData | undefined>()
const liveMessage = ref('')
const buttonName = computed(() => {
  return showDatatable.value
    ? t('dashboard.showMap')
    : t('dashboard.showDatatable')
})

function toggleView() {
  showDatatable.value = !showDatatable.value
  liveMessage.value = showDatatable.value
    ? t('dashboard.datatableShown')
    : t('dashboard.mapShown')
}
let svg: Selection<BaseType, unknown, HTMLElement, any>
const isMobile = ref<boolean>(false)
const isLargeScreen = ref<boolean>()
const viewBoxX = ref<string>('50 0 1020 420')

const updateIsMobile = () => {
  isMobile.value = window.innerWidth < 700
  isLargeScreen.value = window.innerWidth > 1100
  updateViewBox()
}

const updateViewBox = () => {
  if (isMobile.value && !props.compact) {
    viewBoxX.value = '300 0 620 420'
  } else if (
    props.organisationType === OrganisationTypes.EnvironmentalService
  ) {
    viewBoxX.value = '70 0 1020 420'
  } else {
    viewBoxX.value = '50 0 1020 420'
  }
  if (svg) {
    svg.attr('viewBox', viewBoxX.value)
  }
}

const fetchData = async () => {
  if (mapData.value.length) {
    emit(
      'numberOfOrganisations',
      countMapOrganisations(props.organisationType, mapData.value)
    )
    if (isClient) {
      await nextTick()
      await createMap(props.organisationType || '', mapData.value)
    }
    emit('map-loaded')
    return
  }
  try {
    if (props.organisationType === OrganisationTypes.Municipality) {
      mapData.value = await dashboardService.getMunicipalityData()
    } else if (props.organisationType === OrganisationTypes.Province) {
      mapData.value = await dashboardService.getProvinceData()
    } else if (props.organisationType === OrganisationTypes.WaterAuthority) {
      mapData.value = await dashboardService.getWaterAuthorityData()
    } else if (
      props.organisationType === OrganisationTypes.EnvironmentalService
    ) {
      mapData.value = await dashboardService.getEnvironmentalServiceData()
    } else if (props.organisationType === OrganisationTypes.SafetyRegion) {
      mapData.value = await dashboardService.getSafetyData()
    } else if (props.organisationType === OrganisationTypes.GGDRegion) {
      mapData.value = await dashboardService.getGGDRegionData()
    } else if (props.organisationType === OrganisationTypes.TaxCollaboration) {
      mapData.value = await dashboardService.getTaxCollaborationData()
    } else if (props.organisationType === OrganisationTypes.JeugdzorgRegio) {
      mapData.value = await dashboardService.getJeugdzorgRegioData()
    } else {
      mapData.value = []
    }
    emit(
      'numberOfOrganisations',
      countMapOrganisations(props.organisationType, mapData.value)
    )
    if (isClient) {
      await nextTick()
      await createMap(props.organisationType || '', mapData.value)
    }
    emit('map-loaded')
  } catch (error) {
    console.error(
      '[dashboard] Failed to load organisation data for map',
      props.organisationType,
      error
    )
  }
}

function initToolTip() {
  const inverseScaleX =
    props.organisationType === OrganisationTypes.EnvironmentalService
      ? 1 / 1.65
      : 1
  const inverseScaleY = 1 / 1.7
  return select('#ttcontainer-' + props.organisationType)
    .append('div')
    .attr('class', 'tooltip')
    .style('transform', `scale(${inverseScaleX}, ${inverseScaleY})`)
}

function initSvg() {
  const sel = select('#' + svgId.value)
    .attr('preserveAspectRatio', 'xMidYMin meet')
    .attr('viewBox', viewBoxX.value)
    .classed('svg-content-responsive', true)
  if (props.compact) {
    sel.attr('aria-hidden', 'true').attr('role', null).attr('aria-label', null)
  } else {
    sel
      .attr('aria-hidden', null)
      .attr('role', 'img')
      .attr('aria-label', props.mapLabel)
  }
  return sel
}

function initPath(data: any) {
  const projection = geoIdentity()
    .reflectY(true)
    .reflectX(false)
    .fitSize([1200, 420], data)
  return geoPath(projection)
}

function tooltipHandler(
  d: MouseEvent,
  tooltip: Selection<HTMLDivElement, any, HTMLElement, any>
): ToolTipData | undefined {
  const target = d.target as any
  if (!target.__data__) {
    return
  }
  const tooltipId = 'ttcontainer-' + props.organisationType
  const closeButtonId = 'close-btn-' + props.organisationType
  const localePath = useLocalePath()
  const orgCode = getOrgCode(target.__data__.properties.tooltips[0])
  const orgId = getOrgId(target.__data__.properties.tooltips[0])
  const isJoined = getJoined(target.__data__.properties.tooltips[0])
  const algoCount = getAlgoCount(target.__data__.properties.tooltips[0])
  const isOrgInfoPage = getOrgInfoPage(target.__data__.properties.tooltips[0])
  const algoKey = getAlgoKey(target.__data__.properties.tooltips[0])

  const orgPageUrl = resolveOrgPageUrl(
    localePath,
    orgId,
    isJoined,
    algoCount,
    isOrgInfoPage
  )

  const isGrouped = isGroupedMapType(props.organisationType)
  const orgName = resolveOrgName(target.__data__.properties, isGrouped)

  const orgPage =
    !isJoined || algoCount < 1
      ? t('dashboard.moreInfoOrgPage')
      : t('dashboard.seeOrgPage')

  const classificationString = getClassificationString(
    target.__data__.properties.tooltips[0]
  )
  const classificationColour = getColourByTitle(classificationString)
  const colorBox = `<div class="color-box ${classificationColour}" ></div>`
  const algoPublished = algoCount >= 1 ? algoKey : t('dashboard.noPublications')

  let htmlString = '<b>' + orgName + '</b>'
  htmlString = isMobile.value
    ? colorBox +
      htmlString +
      '<hr>' +
      algoPublished +
      `<button id="${closeButtonId}" class="tooltip-close-btn">&times;</button>`
    : colorBox + htmlString + '</br>'

  const offsets = tooltipOffsets(isMobile.value, props.organisationType)

  tooltip
    .html(htmlString)
    .style('left', offsets.left + 'px')
    .style('top', offsets.top + 'px')
    .attr('aria-live', 'polite')
  const x = document.getElementById(tooltipId)!
  x.style.display = 'block'

  const closeButton = document.getElementById(closeButtonId)
  closeButton?.addEventListener('click', () => hideTooltip(tooltipId))

  const tooltipData: ToolTipData = {
    orgName,
    algoCount,
    orgPage,
    orgPageUrl,
    classificationColour,
    orgCode,
    joined: isJoined,
    algoKey,
    algoPublished,
    orgId,
  }
  return tooltipData
}

function hideTooltip(tooltipId: string) {
  const tooltip = select('#' + tooltipId)
  tooltip.style('display', 'none')
  const x = document.getElementById(tooltipId)!
  if (x) {
    x.style.display = 'none'
  }
}

function getClassificationString(dataObject: DataObject): string {
  if (dataObject.count > 0 || dataObject.showPage) {
    return t('dashboard.legendGreen')
  } else if (dataObject.count === 0 && dataObject.joined) {
    return t('dashboard.legendYellow')
  } else {
    return t('dashboard.legendWhite')
  }
}

function getOrgCode(dataObject: DataObject): string {
  return dataObject.code
}

function getJoined(dataObject: DataObject): boolean {
  return dataObject.joined
}

function getAlgoCount(dataObject: DataObject): number {
  return dataObject.count
}

function getOrgInfoPage(dataObject: DataObject): boolean {
  return dataObject.showPage
}

function getAlgoKey(dataObject: DataObject): string {
  return dataObject.key
}

function getOrgId(dataObject: DataObject): string {
  return dataObject.orgId
}

function getColourByTitle(title: string): string | undefined {
  const result = legendData.find((item) => item.title === title)
  return result ? result.className : undefined
}

function objectTypeOverlay(d: any, organisationData: DocumentCount[]): string {
  const code = d.properties.statcode || d.properties.od_code
  const dataObject = organisationData.find((x) => x.identifier === code)
  if (dataObject !== undefined) {
    d.properties.tooltips = [
      {
        key:
          dataObject.number_of_algorithmdescriptions === 1
            ? t('dashboard.singlePublishedAlgorithmDescription', {
                n: dataObject.number_of_algorithmdescriptions,
              })
            : t('dashboard.publishedAlgorithmDescriptions', {
                n: dataObject.number_of_algorithmdescriptions,
              }),
        count: dataObject.number_of_algorithmdescriptions,
        showPage: dataObject.show_page,
        joined: dataObject.joined,
        identifier: dataObject.identifier,
        code: dataObject.code,
        orgId: dataObject.org_id,
        name: dataObject.name,
      },
    ]
    if (
      dataObject.number_of_algorithmdescriptions > 0 ||
      dataObject.show_page
    ) {
      return 'rgb(85, 177, 165)'
    } else if (
      dataObject.number_of_algorithmdescriptions === 0 &&
      dataObject.joined
    ) {
      return 'rgb(237, 208, 136)'
    }
  }
  return 'rgb(255, 255, 255)'
}
async function createMap(
  organisationType: string,
  organisationData: DocumentCount[]
): Promise<void> {
  if (!props.geojsonFile) {
    console.warn(
      '[dashboard] Missing geojson filename for organisation type',
      organisationType
    )
    return
  }

  // Gate: grouped mode is active for the grouped map types (tax collaborations
  // and jeugdzorgregio's).
  const isGrouped = isGroupedMapType(organisationType)

  // Build a statcode→code lookup once (only used in grouped mode).
  const groupLookup: Map<string, string> = isGrouped
    ? new Map(organisationData.map((r) => [r.identifier, r.code]))
    : new Map()

  // Statcodes belonging to a group that is known in ROO (issue 1143). Only these
  // municipalities are coloured and interactive; everything else (non-members and
  // members of ROO-unknown placeholder groups) is greyed out and non-hoverable.
  const knownLookup: Set<string> = isGrouped
    ? new Set(
        organisationData.filter((r) => r.known_in_roo).map((r) => r.identifier)
      )
    : new Set()

  const overlayHandler = objectTypeOverlay
  const tooltip = props.compact ? null : initToolTip()
  const svg = initSvg()
  let path: GeoPath<any, GeoPermissibleObjects> = geoPath()
  let rawFeatures: GeoJson['features'] = []
  let GeoJSON: GeoJson
  try {
    GeoJSON = await loadGeoJson(props.geojsonFile)
  } catch (error) {
    console.error(
      '[dashboard] Failed to load geojson',
      props.geojsonFile,
      error
    )
    return
  }

  path = initPath(GeoJSON)
  rawFeatures = GeoJSON.features

  svg
    .selectAll('path')
    .data(rawFeatures)
    .enter()
    .append('path')
    .attr('id', (d: any) => {
      return (
        organisationType + '-' + d.properties.statnaam ||
        d.properties.waterschap ||
        d.properties.od_naam
      )
    })
    .attr('d', (d: any) => path(d))
    .attr('stroke', 'grey')
    .join('path')
    .attr('fill', (d: any) => {
      if (isGrouped && !knownLookup.has(d.properties.statcode)) {
        // Non-members and members of ROO-unknown groups: render grey
        return 'rgb(180, 180, 180)'
      }
      return overlayHandler(d, organisationData)
    })
    // Greyed municipalities (non-members or ROO-unknown groups) must not be
    // hoverable (also prevents tooltip crash)
    .style('pointer-events', (d: any) => {
      if (isGrouped && !knownLookup.has(d.properties.statcode)) {
        return 'none'
      }
      return null
    })

  let isAreaClicked = false

  // Helper to highlight the whole collaboration group in grouped mode
  const applyGroupHighlight = (hoveredCode: string | undefined) => {
    if (!isGrouped || !hoveredCode) return
    svg.selectAll('path').classed('tax-group-highlight', (d: any) => {
      const statcode = d.properties?.statcode
      return !!statcode && groupLookup.get(statcode) === hoveredCode
    })
  }

  const clearGroupHighlight = () => {
    if (isGrouped) {
      svg.selectAll('path').classed('tax-group-highlight', false)
    }
  }

  svg
    .selectAll('path')
    .on('click', function (event: MouseEvent) {
      if (props.compact) {
        return
      }
      const target = event.target as any
      const hoveredCode = isGrouped
        ? groupLookup.get(target?.__data__?.properties?.statcode)
        : undefined
      clearGroupHighlight()
      applyGroupHighlight(hoveredCode)
      tooltipData.value = tooltipHandler(event, tooltip!)
      const x = document.getElementById('ttcontainer-' + organisationType)!
      x.setAttribute('aria-hidden', isLargeScreen.value ? 'true' : 'false')
      x.style.display = 'block'
      isAreaClicked = true
    })
    .on('mouseover', function (event: MouseEvent) {
      if (props.compact || isAreaClicked) return
      const target = event.target as any
      const hoveredCode = isGrouped
        ? groupLookup.get(target?.__data__?.properties?.statcode)
        : undefined
      clearGroupHighlight()
      applyGroupHighlight(hoveredCode)
      tooltipHandler(event, tooltip!)
      const x = document.getElementById('ttcontainer-' + organisationType)!
      x.style.display = 'block'
      x.setAttribute('aria-hidden', 'false')
    })
    .on('mouseout', function () {
      if (props.compact) return
      clearGroupHighlight()
      if (!isAreaClicked) {
        hideTooltip('ttcontainer-' + organisationType)
      }
      isAreaClicked = false
    })
  if (!props.compact) {
    svg.on('touchend focusout', function () {
      clearGroupHighlight()
      hideTooltip('ttcontainer-' + organisationType)
      isAreaClicked = false
    })
  }
}

function onEscapeKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    hideTooltip('ttcontainer-' + props.organisationType)
  }
}

onMounted(async () => {
  if (isClient) {
    isMobile.value = window.innerWidth < 700
    isLargeScreen.value = window.innerWidth > 1100
    window.addEventListener('resize', updateIsMobile)
    window.addEventListener('keydown', onEscapeKeydown)
    updateViewBox()
  }
  svg = select('#' + svgId.value).attr('viewBox', viewBoxX.value)
  showDatatable.value = false
  await nextTick()
  await fetchData()
})

onBeforeUnmount(() => {
  if (isClient) {
    window.removeEventListener('keydown', onEscapeKeydown)
    window.removeEventListener('resize', updateIsMobile)
  }
})
</script>

<style scoped>
.hidden-tooltip {
  display: none;
}

/* Hidden until hovered; the map script shows it by setting element.style.display. */
.tooltip-container {
  display: none;
}

.tooltip-container :deep(.tooltip-close-btn) {
  position: absolute;
  top: -5px;
  right: -5px;
  background-color: transparent;
  border: none;
  color: red;
  font-size: 1.5rem;
  cursor: pointer;
  line-height: 1;
}

.tooltip-container :deep(.tooltip-close-btn:hover) {
  color: darkred;
}

.transform {
  transform: scaleY(1.7);
}

.transfor-environservice {
  transform: scaleX(1.65) scaleY(1.7);
}

.content-map .column-65 {
  overflow-x: clip;
}

.svg-content-responsive {
  display: inline-block;
  position: absolute;
  top: 10px;
  left: 0;
  width: 100%;
  box-sizing: initial;
  stroke-width: 0.7;
  outline: none;
  box-shadow: none !important;
}

.svg-content-responsive[aria-hidden='true'] {
  display: inline-block !important;
}

@media (max-width: 768px) {
  .svg-content-responsive {
    top: 40px;
  }

  /* compact (carousel) mode doesn't need the extra top offset added for dashboard */
  .content-map-compact .svg-content-responsive {
    top: 10px;
  }
}

.svg-content-responsive :deep(path:active),
.svg-content-responsive :deep(path:focus),
.svg-content-responsive :deep(path:hover) {
  stroke-width: 2;
  cursor: pointer;
  stroke: rgb(127, 86, 217);
}

/* Grouped collaboration highlight — only applied in taxCollaboration mode */
.svg-content-responsive :deep(path.tax-group-highlight) {
  stroke-width: 2;
  stroke: rgb(127, 86, 217);
}

.svg-container {
  display: inline-block;
  position: relative;
  width: 100%;
  vertical-align: top;
  outline: none;
}

.tooltip-container :deep(.tooltip) {
  background-color: white;
  border: 1px solid #e6e6e6;
  font-size: 1rem;
  padding: 18px;
  pointer-events: auto;
  position: absolute;
  max-width: 100%;
  margin-left: 120px;
  white-space: normal;
  word-wrap: break-word;
  hyphens: auto;
  transform-origin: left center;
}

.tooltip-container :deep(.tooltip a) {
  pointer-events: auto;
  color: blue;
  text-decoration: underline;
}

.tooltip-container :deep(.color-box) {
  display: inline-block;
  width: 1rem;
  height: 1rem;
  border: 0.1rem solid grey;
  align-content: center;
  margin-right: 0.5rem;
  vertical-align: middle;
}

.tooltip-container :deep(.legendgreen-background) {
  background-color: rgba(85, 177, 165, 0.8);
}

.tooltip-container :deep(.legendyellow-background) {
  background-color: rgba(237, 208, 136, 0.8);
}

.tooltip-container :deep(.legendwhite-background) {
  background-color: rgba(255, 0, 0, 0);
}

.column-35 {
  width: 35%;
  flex: 1;
  height: 50px !important;
}

.column-65 {
  width: 65%;
  flex: 1;
  height: 650px;
}

.float-left {
  float: left;
}

.float-right {
  float: right;
}

.content-map {
  height: 650px;
}

.content-map-compact {
  overflow: hidden;
}

.column-full {
  width: 100%;
  /* viewBox ratio (420/1020 ≈ 41.2%) × scaleY(1.7) ≈ 70% + top-offset headroom → 75% */
  padding-bottom: 75%;
  height: 0;
  overflow: hidden;
}

@media (max-width: 1100px) {
  .float-left,
  .float-right {
    float: none;
  }

  .column-35 {
    order: 2;
    width: 60%;
  }

  .column-65 {
    min-height: 750px;
    order: 1;
    width: 100%;
  }

  .content-map {
    display: flex;
    flex-direction: column;
    height: auto;
  }

  .tooltip-container :deep(.tooltip) {
    position: absolute;
    margin-left: 120px;
    max-width: none;
  }
}

@media (max-width: 900px) {
  .column-65 {
    min-height: 600px;
  }
}

@media (max-width: 800px) {
  .column-65 {
    min-height: 550px;
  }
}

@media (max-width: 700px) {
  .column-35 {
    width: 100%;
  }

  .column-65 {
    min-height: 800px;
  }
}

@media (max-width: 600px) {
  .column-65 {
    min-height: 650px;
  }
}

@media (max-width: 500px) {
  .column-65 {
    min-height: 550px;
  }
}

@media (max-width: 400px) {
  .column-65 {
    min-height: 450px;
  }
}
</style>
