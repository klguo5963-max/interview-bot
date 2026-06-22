<template>
  <div class="knowledge-map">
    <div class="km-header">
      <div class="km-title">🧠 知识图谱</div>
    </div>

    <!-- 总进度 -->
    <div class="km-total-bar">
      <div class="km-total-fill" :style="{ width: totalProgress + '%' }"></div>
    </div>
    <div class="km-total-cards">
      <div class="km-tc-card">
        <span class="km-tc-num green">{{ totalCovered }}</span>
        <span class="km-tc-label">已覆盖</span>
      </div>
      <div class="km-tc-card">
        <span class="km-tc-num">{{ totalQuestions }}</span>
        <span class="km-tc-label">总题数</span>
      </div>
      <div class="km-tc-card">
        <span class="km-tc-num blue">{{ totalProgress }}%</span>
        <span class="km-tc-label">覆盖度</span>
      </div>
    </div>

    <div class="card-grid">
      <div
        v-for="cat in categories"
        :key="cat.id"
        class="card"
        @click="$emit('selectCategory', cat.name)"
      >
        <div class="card-icon">{{ cat.icon }}</div>
        <div class="card-name">{{ cat.name }}</div>
        <div class="card-stats">
          <span class="card-count">{{ cat.total }}题</span>
          <span class="card-covered" v-if="cat.covered > 0">{{ cat.covered }}道已出</span>
        </div>
        <div class="card-progress">
          <div class="card-progress-fill" :style="{ width: cat.progress + '%' }"></div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'

const categories = ref([])

onMounted(async () => {
  try {
    const resp = await fetch('/api/categories')
    if (resp.ok) categories.value = await resp.json()
  } catch (e) {
    console.warn('加载类目失败:', e)
  }
})

const totalQuestions = computed(() => categories.value.reduce((s, c) => s + c.total, 0))
const totalCovered = computed(() => categories.value.reduce((s, c) => s + c.covered, 0))
const totalProgress = computed(() =>
  totalQuestions.value ? Math.round(totalCovered.value / totalQuestions.value * 100) : 0
)
</script>

<style scoped>
.knowledge-map {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.km-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
}

.km-title {
  font-size: 16px;
  font-weight: 800;
  color: #e8eaed;
}

.km-subtitle {
  font-size: 12px;
  color: #9aa0a8;
}

/* v0.25 总进度条 */
.km-total-bar {
  height: 10px;
  background: rgba(255,255,255,0.06);
  border-radius: 5px;
  overflow: hidden;
  margin-bottom: 4px;
}
.km-total-fill {
  height: 100%;
  background: linear-gradient(90deg, #6b9aff, #4caf50);
  border-radius: 5px;
  transition: width 0.3s;
}
.km-total-stats {
  display: flex;
  align-items: baseline;
  gap: 4px;
  margin-bottom: 8px;
}
.km-total-covered { font-size: 24px; font-weight: 800; color: #4caf50; }
.km-total-sep { font-size: 18px; color: #5a6068; }
.km-total-all { font-size: 20px; color: #9aa0a8; font-weight: 600; }
.km-total-pct { font-size: 14px; color: #6b9aff; margin-left: 8px; font-weight: 700; }

/* 总进度三卡片 */
.km-total-cards {
  display: flex;
  gap: 8px;
  margin-bottom: 8px;
}
.km-tc-card {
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
.km-tc-num { font-size: 22px; font-weight: 800; color: #e8eaed; }
.km-tc-num.green { color: #4caf50; }
.km-tc-num.blue { color: #6b9aff; }
.km-tc-label { font-size: 11px; color: #9aa0a8; }

.progress-bar {
  height: 6px;
  background: rgba(255,255,255,0.06);
  border-radius: 3px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #1e88e5, #42a5f5);
  border-radius: 3px;
  transition: width 0.3s;
}

.card-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 16px;
}

.card {
  background: rgba(15,20,35,0.6);
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 12px;
  padding: 22px 18px;
  cursor: pointer;
  transition: all 0.2s;
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 120px;
}

.card:hover {
  border-color: rgba(79,136,255,0.25);
  background: rgba(79,136,255,0.04);
  transform: translateY(-2px);
}

.card-icon {
  font-size: 28px;
  line-height: 1;
}

.card-name {
  font-size: 13px;
  font-weight: 700;
  color: #e8eaed;
  line-height: 1.3;
}

.card-stats {
  display: flex;
  gap: 8px;
  font-size: 11px;
  color: #9aa0a8;
}

.card-covered {
  color: #81c784;
}

.card-progress {
  height: 4px;
  background: rgba(255,255,255,0.04);
  border-radius: 2px;
  overflow: hidden;
  margin-top: 4px;
}

.card-progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #4caf50, #81c784);
  border-radius: 2px;
  transition: width 0.3s;
}
</style>
