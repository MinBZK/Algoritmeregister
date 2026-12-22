<template>
  <Icon :name="props.name" :class="['nuxt-icon', sizeClass]" />
</template>

<script setup lang="ts">
// The size is applied through a class, not the `size` prop of <Icon>: that prop
// renders an inline style="font-size:…", which the CSP (style-src-attr) blocks.
type IconSize = '0.8em' | '0.9em' | '1em' | '1.2em'

const props = withDefaults(defineProps<{ name: string; size?: IconSize }>(), {
  size: '1em',
})

const sizeClass = computed(() => `nuxt-icon--${props.size.replace('.', '-')}`)
</script>

<style scoped>
.nuxt-icon {
  display: inline-block !important;
  align-items: center;
  vertical-align: middle;
  line-height: 1;
}

.nuxt-icon--0-8em {
  font-size: 0.8em;
}

.nuxt-icon--0-9em {
  font-size: 0.9em;
}

.nuxt-icon--1em {
  font-size: 1em;
}

.nuxt-icon--1-2em {
  font-size: 1.2em;
}
</style>
