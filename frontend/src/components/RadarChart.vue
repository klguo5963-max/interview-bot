<template>
  <div class="radar-wrap">
    <canvas ref="canvas" :width="size" :height="size"></canvas>
    <div class="legend" v-if="dimensions.length">
      <span class="legend-dot data"></span> 你的水平
      <span class="legend-dot grid"></span> 满分 (5.0)
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, watch, nextTick } from 'vue'

const props = defineProps({
  dimensions: { type: Array, default: () => [] },
  size: { type: Number, default: 420 },
})

const canvas = ref(null)

function draw() {
  const c = canvas.value
  if (!c || !props.dimensions.length) return
  const ctx = c.getContext('2d')
  const S = props.size
  const cx = S / 2
  const cy = S / 2
  const radius = S / 2 - 50

  // DPR for sharp rendering
  const dpr = window.devicePixelRatio || 1
  c.width = S * dpr
  c.height = S * dpr
  c.style.width = S + 'px'
  c.style.height = S + 'px'
  ctx.scale(dpr, dpr)

  ctx.clearRect(0, 0, S, S)

  const n = props.dimensions.length
  const angleStep = (Math.PI * 2) / n
  const startAngle = -Math.PI / 2

  // ── Grid background ──
  // Draw a subtle dark fill behind the chart
  ctx.beginPath()
  for (let i = 0; i <= n; i++) {
    const angle = startAngle + (i % n) * angleStep
    const x = cx + radius * Math.cos(angle)
    const y = cy + radius * Math.sin(angle)
    if (i === 0) ctx.moveTo(x, y)
    else ctx.lineTo(x, y)
  }
  ctx.closePath()
  ctx.fillStyle = 'rgba(10, 14, 28, 0.5)'
  ctx.fill()

  // ── Grid lines (5 concentric levels) ──
  for (let level = 1; level <= 5; level++) {
    const r = (radius / 5) * level
    ctx.beginPath()
    for (let i = 0; i <= n; i++) {
      const angle = startAngle + (i % n) * angleStep
      const x = cx + r * Math.cos(angle)
      const y = cy + r * Math.sin(angle)
      if (i === 0) ctx.moveTo(x, y)
      else ctx.lineTo(x, y)
    }
    ctx.closePath()
    ctx.strokeStyle = level === 5 ? 'rgba(255,255,255,0.2)' : 'rgba(255,255,255,0.08)'
    ctx.lineWidth = level === 5 ? 1.5 : 0.8
    ctx.stroke()

    // Score label (top axis)
    const lx = cx
    const ly = cy - r
    ctx.fillStyle = 'rgba(255,255,255,0.25)'
    ctx.font = '10px sans-serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(String(level), lx, ly - 8)
  }

  // ── Axis lines ──
  for (let i = 0; i < n; i++) {
    const angle = startAngle + i * angleStep
    const x = cx + radius * Math.cos(angle)
    const y = cy + radius * Math.sin(angle)
    ctx.beginPath()
    ctx.moveTo(cx, cy)
    ctx.lineTo(x, y)
    ctx.strokeStyle = 'rgba(255,255,255,0.08)'
    ctx.lineWidth = 1
    ctx.stroke()
  }

  // ── Data Polygon ──
  const data = props.dimensions
  ctx.beginPath()
  for (let i = 0; i <= n; i++) {
    const idx = i % n
    const score = Math.min(Math.max(data[idx].score || 0, 0), 5)
    const r = (radius / 5) * score
    const angle = startAngle + idx * angleStep
    const x = cx + r * Math.cos(angle)
    const y = cy + r * Math.sin(angle)
    if (i === 0) ctx.moveTo(x, y)
    else ctx.lineTo(x, y)
  }
  ctx.closePath()
  ctx.fillStyle = 'rgba(79, 136, 255, 0.2)'
  ctx.fill()
  ctx.strokeStyle = '#5b9aff'
  ctx.lineWidth = 2.5
  ctx.stroke()

  // ── Data Points ──
  for (let i = 0; i < n; i++) {
    const score = Math.min(Math.max(data[i].score || 0, 0), 5)
    const r = (radius / 5) * score
    const angle = startAngle + i * angleStep
    const x = cx + r * Math.cos(angle)
    const y = cy + r * Math.sin(angle)
    ctx.beginPath()
    ctx.arc(x, y, 5, 0, Math.PI * 2)
    ctx.fillStyle = '#5b9aff'
    ctx.fill()
    ctx.strokeStyle = '#fff'
    ctx.lineWidth = 1.5
    ctx.stroke()
  }

  // ── Axis Labels ──
  for (let i = 0; i < n; i++) {
    const angle = startAngle + i * angleStep
    const labelR = radius + 28
    const x = cx + labelR * Math.cos(angle)
    const y = cy + labelR * Math.sin(angle)

    // Icon + name
    ctx.fillStyle = '#c8ccd0'
    ctx.font = '13px sans-serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(`${data[i].icon || ''} ${data[i].name || ''}`, x, y - 10)

    // Score value (larger, bold)
    ctx.fillStyle = '#fff'
    ctx.font = 'bold 16px sans-serif'
    ctx.fillText(String(data[i].score || 0), x, y + 14)
  }
}

onMounted(() => {
  nextTick(draw)
})

watch(() => props.dimensions, () => {
  nextTick(draw)
}, { deep: true })
</script>

<style scoped>
.radar-wrap {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.radar-wrap canvas {
  display: block;
}

.legend {
  display: flex;
  gap: 16px;
  font-size: 11px;
  color: #9aa0a8;
  align-items: center;
}

.legend-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  vertical-align: middle;
  margin-right: 4px;
}
.legend-dot.data { background: #5b9aff; }
.legend-dot.grid {
  background: transparent;
  border: 1.5px solid rgba(255,255,255,0.2);
}
</style>
