<template>
  <div class="map-carousel" @mouseenter="pauseTimer" @mouseleave="resumeTimer">
    <h3 class="carousel-title">
      {{ currentMapTitle }}
    </h3>
    <NuxtLink
      class="carousel-map-wrapper carousel-map-link"
      :to="dashboardMapLocation"
      :aria-label="dashboardMapLinkLabel"
      :title="t('homepageMapTooltip')"
    >
      <ClientOnly>
        <template #fallback>
          <div class="skeleton-map" />
        </template>

        <div v-if="isCurrentMapLoading" class="skeleton-map" />

        <template v-for="(map, i) in maps" :key="map.type">
          <DashboardBaseMapSvg
            v-if="mountedMaps.has(i)"
            v-show="i === currentIndex && !isCurrentMapLoading"
            :organisation-type="map.type"
            :geojson-file="map.geojsonFile"
            :map-label="t(map.labelKey)"
            :compact="true"
            @map-loaded="onMapLoaded(i)"
          />
        </template>
      </ClientOnly>
    </NuxtLink>
    <div class="carousel-nav">
      <button
        class="nav-arrow"
        :aria-label="t('previousMap')"
        @click.stop="prev"
      >
        &#8249;
      </button>
      <button
        v-for="(map, i) in maps"
        :key="i"
        class="nav-dot"
        :class="{ 'nav-dot--active': i === currentIndex }"
        :aria-label="t(map.titleKey)"
        @click.stop="goTo(i)"
      />
      <button class="nav-arrow" :aria-label="t('nextMap')" @click.stop="next">
        &#8250;
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { OrganisationTypes } from '@/services/aggregates'
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'

const { t } = useI18n()
const localePath = useLocalePath()

const maps = [
  {
    type: OrganisationTypes.Municipality,
    geojsonFile: 'gemeentegrenzen.json',
    titleKey: 'dashboard.municipalities',
    labelKey: 'dashboard.municipalityMapLabel',
  },
  {
    type: OrganisationTypes.WaterAuthority,
    geojsonFile: 'waterschapsgrenzen.json',
    titleKey: 'dashboard.waterAuthorities',
    labelKey: 'dashboard.waterAuthorityMapLabel',
  },
  {
    type: OrganisationTypes.Province,
    geojsonFile: 'provinciegrenzen.json',
    titleKey: 'dashboard.provinces',
    labelKey: 'dashboard.provinceMapLabel',
  },
  {
    type: OrganisationTypes.EnvironmentalService,
    geojsonFile: 'omgevingsdienstgrenzen.json',
    titleKey: 'dashboard.environmentalServices',
    labelKey: 'dashboard.environmentalServiceMapLabel',
  },
  {
    type: OrganisationTypes.SafetyRegion,
    geojsonFile: 'veiligheidsregiosgrenzen.json',
    titleKey: 'dashboard.safetyRegions',
    labelKey: 'dashboard.safetyRegionMapLabel',
  },
  {
    type: OrganisationTypes.GGDRegion,
    geojsonFile: 'GGD-regios.json',
    titleKey: 'dashboard.ggdRegions',
    labelKey: 'dashboard.ggdRegionMapLabel',
  },
]

const startIndex = Math.floor(Date.now() / 86_400_000) % maps.length
const currentIndex = ref(startIndex)
const mountedMaps = ref(new Set<number>([startIndex]))
const loadedMaps = ref(new Set<number>())

const isCurrentMapLoading = computed(
  () =>
    mountedMaps.value.has(currentIndex.value) &&
    !loadedMaps.value.has(currentIndex.value)
)

const currentMap = computed(() => maps[currentIndex.value]!)
const currentMapTitle = computed(() =>
  t(currentMap.value?.titleKey ?? 'homepageMapDefaultTitle')
)
const dashboardMapLinkLabel = computed(() =>
  unescapeI18nParam(
    t('homepageMapDashboardLink', { map: currentMapTitle.value })
  )
)
const dashboardMapLocation = computed(
  () => `${localePath('dashboard')}#map-${currentMap.value.type}`
)

const onMapLoaded = (i: number) => {
  loadedMaps.value = new Set([...loadedMaps.value, i])
}

const goTo = (i: number) => {
  mountedMaps.value = new Set([...mountedMaps.value, i])
  currentIndex.value = i
  resetTimer()
}
const prev = () => goTo((currentIndex.value - 1 + maps.length) % maps.length)
const next = () => goTo((currentIndex.value + 1) % maps.length)

let timer: ReturnType<typeof setInterval> | null = null
let paused = false

const startTimer = () => {
  timer = setInterval(() => {
    if (!paused) next()
  }, 10000)
}

const resetTimer = () => {
  if (timer) clearInterval(timer)
  startTimer()
}

const pauseTimer = () => {
  paused = true
}

const resumeTimer = () => {
  paused = false
}

onMounted(() => startTimer())
onUnmounted(() => {
  if (timer) clearInterval(timer)
})
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;

.map-carousel {
  display: flex;
  flex-direction: column;
  gap: 0.5em;
  padding: 0.5em;
}

.carousel-title {
  color: colors.$primary-darker;
  margin: 0 0 0.25em 0;
  font-size: 1.1rem;
  text-align: center;
}

.carousel-map-wrapper {
  cursor: pointer;
  position: relative;
  flex: 1;
  display: block;
  color: inherit;
  text-decoration: none;
}

.carousel-map-link:focus-visible {
  border-color: transparent;
  box-shadow: none !important;
  outline: 2px solid colors.$primary-darker;
  outline-offset: 2px;
}

.carousel-map-link:focus:not(:focus-visible) {
  border-color: transparent;
  box-shadow: none !important;
  outline: 0;
}

.carousel-nav {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.5em;
  padding-top: 0.25em;
}

.nav-arrow {
  background: none;
  border: none;
  font-size: 1.8rem;
  color: colors.$primary;
  cursor: pointer;
  line-height: 1;
  padding: 0 0.25em 0.2em;

  &:hover {
    color: colors.$primary-darker;
  }
}

.nav-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 2px solid colors.$primary;
  background: transparent;
  cursor: pointer;
  padding: 0;
  transition: background 0.2s;

  &--active {
    background: colors.$primary;
  }

  &:hover {
    background: colors.$primary;
  }
}
</style>
