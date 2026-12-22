<template>
  <div :id="legendId" class="legend">
    <table class="legend-table">
      <thead>
        <tr>
          <th scope="col" class="visually-hidden">Kleur</th>
          <th scope="col" class="visually-hidden">Betekenis</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in data" :key="item.title">
          <td class="legend-item">
            <!-- An SVG fill attribute instead of an inline background colour,
                 which the CSP (style-src-attr) blocks. -->
            <svg
              class="legend-item-shape"
              viewBox="0 0 1 1"
              role="presentation"
              focusable="false"
            >
              <rect width="1" height="1" :fill="item.colour" />
            </svg>
          </td>
          <td>
            {{ item.title }}
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script lang="ts">
export default defineComponent({
  props: {
    data: {
      type: Array as () => { title: string; colour: string }[],
      default() {
        return []
      },
    },
    legendId: {
      type: String,
      default: '',
    },
  },
})
</script>

<style scoped lang="scss">
@use '/assets/styles/colors' as colors;

.legend-table {
  border: 0.1rem solid colors.$tooltip-border;
  font-size: 14px;
  align-content: center;
}

.legend-item {
  align-content: center;
  width: 1em;
}

.legend-item-shape {
  display: block;
  height: 1rem;
  width: 1rem;
  border: 0.1rem solid grey;
}

@media (max-width: 768) {
  .legend-table {
    width: 40%;
  }
}
</style>
