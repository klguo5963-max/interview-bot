<template>
  <div class="detail" v-if="record">
    <button class="back-btn" @click="$emit('back')">← 返回</button>
    <div class="export-btns" v-if="record.id">
      <button class="export-btn" @click="exportMD">导出 MD</button>
      <button class="export-btn" @click="exportDOCX">导出 DOCX</button>
    </div>

    <!-- 全维标记 -->
    <div v-if="record.mode === 'full'" class="mode-badge">🎯 全维练习</div>

    <!-- 顶部概要（仅 JD 模式） -->
    <div class="summary" v-if="record.mode !== 'full'">
      <div class="summary-left">
        <div class="summary-date">{{ record.date }}</div>
        <div class="summary-jd">{{ record.config?.jd || '' }}</div>
      </div>
      <div class="summary-right">
        <div class="big-score">{{ Math.round(record.report?.overall_score || 0) }}</div>
        <div class="verdict" :class="vClass">{{ record.report?.final_verdict || '' }}</div>
      </div>
    </div>

    <!-- 逐题 -->
    <div v-for="(r, i) in record.rounds" :key="i" class="round">
      <div class="round-header">第 {{ i + 1 }} 题</div>
      <div class="qa-item">
        <div class="qa-label">❓ 题目</div>
        <div class="qa-text">{{ r.question?.question || '' }}</div>
      </div>
      <div class="qa-item" v-if="r.user_answer">
        <div class="qa-label">💬 我的回答</div>
        <div class="qa-text">{{ r.user_answer }}</div>
      </div>
      <div class="qa-item" v-if="r.reference_answer">
        <div class="qa-label">📖 参考答案</div>
        <div class="qa-text ref-answer">{{ r.reference_answer }}</div>
      </div>
      <template v-for="(fup, fi) in (r.follow_ups || [])" :key="'f' + fi">
        <div class="qa-item">
          <div class="qa-label">🔍 追问 {{ fi + 1 }}</div>
          <div class="qa-text">{{ fup }}</div>
        </div>
        <div class="qa-item" v-if="(r.drill_answers || [])[fi]">
          <div class="qa-label">💬 追问回答 {{ fi + 1 }}</div>
          <div class="qa-text">{{ (r.drill_answers || [])[fi] }}</div>
        </div>
      </template>
      <div class="qa-item" v-if="r.evaluation">
        <div class="qa-label">⭐ 评分 {{ r.evaluation.score }}/5</div>
        <div class="qa-text" v-if="r.evaluation.highlights">✅ {{ r.evaluation.highlights }}</div>
        <div class="qa-text" v-if="r.evaluation.missing_points">💡 {{ r.evaluation.missing_points }}</div>
        <div class="qa-text" v-if="r.evaluation.improvement">📈 {{ r.evaluation.improvement }}</div>
      </div>
    </div>

    <!-- 报告 -->
    <div class="report-section" v-if="record.report">
      <div class="section-title">📊 综合评价报告</div>
      <div class="dims">
        <div v-for="d in record.report.dimensions" :key="d.name" class="dim">
          <div class="dim-header">
            <span>{{ d.name }}</span>
            <span class="dim-score">{{ Math.round(d.score) }}</span>
          </div>
          <div class="dim-bar"><div class="dim-fill" :style="{ width: d.score + '%' }"></div></div>
          <div class="dim-summary">{{ d.summary }}</div>
        </div>
      </div>
      <div class="tips" v-if="record.report.improvement_tips?.length">
        <div class="section-title">🎁 通关锦囊</div>
        <ul><li v-for="(tip, i) in record.report.improvement_tips" :key="i">{{ tip }}</li></ul>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps(['record'])
defineEmits(['back'])

function download(url, filename) {
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
}

function exportMD() {
  download(`/api/history/${props.record.id}/export?format=md`, `面试报告_${props.record.id}.md`)
}

function exportDOCX() {
  download(`/api/history/${props.record.id}/export?format=docx`, `面试报告_${props.record.id}.docx`)
}

const vClass = computed(() => {
  const v = props.record?.report?.final_verdict || ''
  if (v.includes('通过')) return 'pass'
  if (v.includes('待定')) return 'hold'
  return 'fail'
})
</script>

<style scoped>
.detail {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.back-btn {
  align-self: flex-start;
  padding: 6px 16px;
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 6px;
  background: transparent;
  color: #6b9aff;
  font-size: 13px;
  cursor: pointer;
}

.export-btns { display: flex; gap: 6px; }
.export-btn {
  padding: 6px 12px;
  border: 1px solid rgba(79,136,255,0.3);
  border-radius: 6px;
  background: rgba(79,136,255,0.06);
  color: #6b9aff;
  font-size: 12px;
  cursor: pointer;
}
.export-btn:hover { background: rgba(79,136,255,0.15); }

.summary {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-bottom: 12px;
  border-bottom: 1px solid rgba(255,255,255,0.06);
}

.summary-date { font-size: 13px; color: #9aa0a8; }
.summary-jd { font-size: 12px; color: #5a6068; margin-top: 2px; }
.mode-badge {
  font-size: 13px;
  font-weight: 700;
  color: #ffd700;
  padding: 6px 12px;
  background: rgba(255,215,0,0.08);
  border: 1px solid rgba(255,215,0,0.15);
  border-radius: 6px;
  align-self: flex-start;
}
.big-score { font-size: 36px; font-weight: 900; color: #ffd700; }
.verdict { font-size: 14px; font-weight: 700; text-align: right; }
.verdict.pass { color: #81c784; }
.verdict.hold { color: #ffb74d; }
.verdict.fail { color: #e57373; }

.round {
  background: rgba(10,14,28,0.3);
  border: 1px solid rgba(255,255,255,0.04);
  border-radius: 8px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.round-header {
  font-size: 13px;
  font-weight: 700;
  color: #e8eaed;
}

.qa-item { display: flex; flex-direction: column; gap: 2px; }
.qa-label { font-size: 11px; font-weight: 600; color: #9aa0a8; }
.qa-text { font-size: 13px; line-height: 1.5; color: #e8eaed; white-space: pre-wrap; }
.ref-answer { color: #c4a000; }

.report-section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.section-title { font-size: 15px; font-weight: 700; color: #ffd700; }

.dims { display: flex; flex-direction: column; gap: 8px; }
.dim { display: flex; flex-direction: column; gap: 2px; }
.dim-header { display: flex; justify-content: space-between; font-size: 13px; }
.dim-score { font-weight: 700; }
.dim-bar { height: 5px; background: rgba(255,255,255,0.06); border-radius: 3px; overflow: hidden; }
.dim-fill { height: 100%; background: linear-gradient(90deg, #1e88e5, #42a5f5); border-radius: 3px; }
.dim-summary { font-size: 12px; color: #9aa0a8; }

.tips ul { padding-left: 18px; }
.tips li { font-size: 13px; line-height: 1.6; color: #9aa0a8; }
</style>
