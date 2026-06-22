<template>
  <div class="report" v-if="report">
    <h2>📊 综合评价报告</h2>

    <!-- 总分 -->
    <div class="overall">
      <span class="big-score">{{ Math.round(report.overall_score) }}</span>
      <span class="verdict" :class="verdictClass">{{ report.final_verdict }}</span>
    </div>

    <!-- 维度 -->
    <div class="dims">
      <div v-for="d in report.dimensions" :key="d.name" class="dim">
        <div class="dim-header">
          <span class="dim-name">{{ d.name }}</span>
          <span class="dim-score">{{ Math.round(d.score) }}</span>
        </div>
        <div class="dim-bar">
          <div class="dim-fill" :style="{ width: d.score + '%' }"></div>
        </div>
        <div class="dim-summary">{{ d.summary }}</div>
      </div>
    </div>

    <!-- 逐题复盘 -->
    <div v-if="report.qa_evaluations?.length" class="section">
      <h3>逐题复盘</h3>
      <div v-for="(qa, i) in report.qa_evaluations" :key="i" class="qa-item">
        <div class="qa-q">Q{{ i + 1 }}: {{ qa.question }}</div>
        <div class="qa-score">⭐ {{ qa.score }}/5</div>
        <div class="qa-imp" v-if="qa.improvement">{{ qa.improvement }}</div>
      </div>
    </div>

    <!-- 薪资 -->
    <div class="salary" v-if="report.salary_fit">
      💰 {{ report.salary_fit }}
    </div>

    <!-- 通关锦囊 -->
    <div v-if="report.improvement_tips?.length" class="section">
      <h3>🎁 通关锦囊</h3>
      <ul>
        <li v-for="(tip, i) in report.improvement_tips" :key="i">{{ tip }}</li>
      </ul>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps(['report'])
const report = computed(() => props.report)

const verdictClass = computed(() => {
  const v = report.value?.final_verdict || ''
  if (v.includes('通过')) return 'pass'
  if (v.includes('待定')) return 'hold'
  return 'fail'
})
</script>

<style scoped>
.report {
  margin-top: 20px;
  padding: 20px;
  background: rgba(10,14,28,0.6);
  border: 1px solid rgba(255,215,0,0.08);
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

h2 { font-size: 18px; color: #ffd700; }
h3 { font-size: 15px; color: #e8eaed; }

.overall {
  display: flex;
  align-items: center;
  gap: 12px;
}

.big-score {
  font-size: 48px;
  font-weight: 900;
  color: #ffd700;
}

.verdict {
  font-size: 16px;
  font-weight: 700;
  padding: 4px 14px;
  border-radius: 8px;
}

.verdict.pass { background: rgba(67,160,71,0.15); color: #81c784; }
.verdict.hold { background: rgba(255,183,77,0.15); color: #ffb74d; }
.verdict.fail { background: rgba(229,57,53,0.15); color: #e57373; }

.dims { display: flex; flex-direction: column; gap: 10px; }

.dim { display: flex; flex-direction: column; gap: 3px; }

.dim-header {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
}

.dim-name { color: #9aa0a8; }
.dim-score { font-weight: 700; color: #e8eaed; }

.dim-bar {
  height: 6px;
  background: rgba(255,255,255,0.06);
  border-radius: 3px;
  overflow: hidden;
}

.dim-fill {
  height: 100%;
  background: linear-gradient(90deg, #1e88e5, #42a5f5);
  border-radius: 3px;
  transition: width 0.6s ease;
}

.dim-summary { font-size: 12px; color: #9aa0a8; line-height: 1.5; }

.section { display: flex; flex-direction: column; gap: 8px; }

.qa-item {
  padding: 10px;
  background: rgba(255,255,255,0.02);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.qa-q { font-size: 13px; font-weight: 600; }
.qa-score { font-size: 14px; color: #ffd700; }
.qa-imp { font-size: 12px; color: #9aa0a8; }

.salary {
  font-size: 14px;
  font-weight: 600;
  color: #81c784;
  padding: 8px 0;
}

ul { padding-left: 18px; }
li { font-size: 13px; line-height: 1.6; color: #9aa0a8; }
</style>
