<template>
  <div class="panel">
    <div class="panel-header">
      <h2>📊 类目覆盖度</h2>
    </div>

    <!-- 总览 -->
    <div class="summary-cards" v-if="categories.length > 0">
      <div class="card">
        <span class="card-num">{{ totalCovered }}</span>
        <span class="card-label">已覆盖题</span>
      </div>
      <div class="card">
        <span class="card-num">{{ totalQuestions }}</span>
        <span class="card-label">总题数</span>
      </div>
      <div class="card primary">
        <span class="card-num">{{ overallPercent }}%</span>
        <span class="card-label">总覆盖度</span>
      </div>
    </div>

    <!-- 总进度条 -->
    <div class="overall-bar" v-if="totalQuestions > 0">
      <div class="overall-fill" :style="{ width: overallPercent + '%' }"></div>
    </div>

    <!-- 空状态 -->
    <div v-if="categories.length === 0" class="empty">暂无数据</div>

    <!-- 类目列表 -->
    <div class="list-header" v-if="categories.length > 0">
      <span>类目</span>
      <span class="list-hint">按覆盖度从低到高排列</span>
    </div>

    <div v-for="cat in sortedCategories" :key="cat.id" class="cat-row">
      <div class="cat-info">
        <span class="cat-icon">{{ cat.icon }}</span>
        <span class="cat-name">{{ cat.name }}</span>
        <span class="cat-meta">{{ cat.covered }}/{{ cat.total }}</span>
      </div>
      <div class="cat-bar-wrap">
        <div
          class="cat-bar"
          :style="{ width: cat.progress + '%' }"
          :class="barColor(cat.progress)"
        ></div>
        <span class="cat-pct">{{ Math.round(cat.progress) }}%</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'

const categories = ref([])

onMounted(() => refresh())

async function refresh() {
  try {
    const resp = await fetch('/api/categories')
    if (resp.ok) categories.value = await resp.json()
  } catch (e) { console.warn(e) }
}

const totalQuestions = computed(() => categories.value.reduce((s, c) => s + c.total, 0))
const totalCovered = computed(() => categories.value.reduce((s, c) => s + c.covered, 0))
const overallPercent = computed(() =>
  totalQuestions.value ? Math.round(totalCovered.value / totalQuestions.value * 100) : 0
)

const sortedCategories = computed(() =>
  [...categories.value].sort((a, b) => a.progress - b.progress)
)

function barColor(pct) {
  if (pct >= 80) return 'green'
  if (pct >= 40) return 'yellow'
  return 'red'
}

defineExpose({ refresh })
</script>

<style scoped>
.panel { display: flex; flex-direction: column; gap: 12px; }
.panel-header h2 { font-size: 16px; color: #e8eaed; }

/* ── 概览 ── */
.summary-cards { display: flex; gap: 8px; }
.card {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 10px 6px;
  border-radius: 8px;
  background: rgba(10,14,28,0.3);
  border: 1px solid rgba(255,255,255,0.04);
}
.card-num { font-size: 22px; font-weight: 800; color: #e8eaed; }
.card-label { font-size: 11px; color: #9aa0a8; }
.card.primary .card-num { color: #6b9aff; }

.overall-bar {
  height: 8px;
  background: rgba(255,255,255,0.04);
  border-radius: 4px;
  overflow: hidden;
}
.overall-fill {
  height: 100%;
  background: linear-gradient(90deg, #6b9aff, #4caf50);
  border-radius: 4px;
  transition: width 0.3s;
}

.empty { font-size: 13px; color: #5a6068; padding: 20px 0; text-align: center; }

.list-header {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  color: #e8eaed;
  font-weight: 600;
  padding-top: 4px;
  border-top: 1px solid rgba(255,255,255,0.04);
}
.list-hint { font-size: 11px; color: #5a6068; font-weight: 400; }

/* ── 类目行 ── */
.cat-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 8px 10px;
  background: rgba(10,14,28,0.3);
  border: 1px solid rgba(255,255,255,0.04);
  border-radius: 8px;
}
.cat-info {
  display: flex;
  align-items: center;
  gap: 6px;
}
.cat-icon { font-size: 14px; }
.cat-name { font-size: 13px; color: #e8eaed; font-weight: 500; flex: 1; }
.cat-meta { font-size: 11px; color: #9aa0a8; white-space: nowrap; }

.cat-bar-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 8px;
  background: rgba(255,255,255,0.04);
  border-radius: 4px;
}
.cat-bar {
  height: 100%;
  border-radius: 4px;
  transition: width 0.3s;
  min-width: 2px;
}
.cat-bar.green { background: #4caf50; }
.cat-bar.yellow { background: #ff9800; }
.cat-bar.red { background: #f44336; }
.cat-pct { font-size: 10px; color: #5a6068; min-width: 30px; text-align: right; }
</style>
