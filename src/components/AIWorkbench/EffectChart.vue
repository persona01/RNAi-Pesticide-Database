<template>
  <div class="chart-scroll">
    <svg viewBox="0 0 720 310" role="img" :aria-label="`${chart.title}: ${chart.x_label} and ${chart.y_label}`">
      <text x="72" y="17" class="axis-title">{{ chart.y_label }}</text>
      <g v-for="tick in yTicks" :key="`y-${tick}`">
        <line x1="72" :y1="y(tick)" x2="696" :y2="y(tick)" class="grid" />
        <text x="64" :y="y(tick) + 4" text-anchor="end">{{ number(tick) }}</text>
      </g>
      <path d="M72 30 V250 H696" class="axis" />
      <g v-for="tick in xTicks" :key="`x-${tick}`">
        <line :x1="x(tick)" y1="250" :x2="x(tick)" y2="255" class="axis" />
        <text :x="x(tick)" y="274" text-anchor="middle">{{ number(tick) }}</text>
      </g>
      <polyline v-if="chart.kind !== 'dose_effect'" :points="line" class="effect-line" />
      <circle v-for="(point, index) in chart.points" :key="index" :cx="x(point.x)" :cy="y(point.y)" r="4.5" class="point">
        <title>{{ chart.x_label }}: {{ point.x }}; {{ chart.y_label }}: {{ point.y }}</title>
      </circle>
      <text x="384" y="302" text-anchor="middle" class="axis-title">{{ chart.x_label }}</text>
    </svg>
  </div>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ chart: { type: Object, required: true } })
const extent = computed(() => {
  const xs = props.chart.points.map(point => point.x), ys = props.chart.points.map(point => point.y)
  return { xmin: Math.min(...xs), xmax: Math.max(...xs), ymin: Math.min(0, ...ys), ymax: Math.max(0, ...ys) }
})
const x = value => 72 + (value - extent.value.xmin) / (extent.value.xmax - extent.value.xmin || 1) * 624
const y = value => 250 - (value - extent.value.ymin) / (extent.value.ymax - extent.value.ymin || 1) * 220
const ticks = (min, max) => [...new Set([min, (min + max) / 2, max])]
const xTicks = computed(() => ticks(extent.value.xmin, extent.value.xmax))
const yTicks = computed(() => ticks(extent.value.ymin, extent.value.ymax))
const line = computed(() => props.chart.points.map(point => `${x(point.x)},${y(point.y)}`).join(' '))
const number = value => Number(value.toPrecision(4)).toString()
</script>

<style scoped>
.chart-scroll { overflow-x: auto; } svg { width: 100%; min-width: 420px; display: block; }
text { fill: var(--ui-text-muted); font-size: 12px; } .axis-title { fill: var(--ui-text); font-size: 13px; }
.axis { stroke: var(--ui-chart-axis); fill: none; } .grid { stroke: var(--ui-chart-grid); }
.effect-line { fill: none; stroke: var(--ui-primary); stroke-width: 2; } .point { fill: var(--ui-primary); stroke: white; stroke-width: 1; }
</style>
