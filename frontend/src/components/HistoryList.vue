<template>
  <div class="history-list">
    <div class="sidebar-title">📋 历史记录</div>

    <!-- Tab 切换 -->
    <div class="tabs">
      <button
        class="tab"
        :class="{ active: activeTab === 'jd' }"
        @click="activeTab = 'jd'"
      >
        岗位模拟
        <span class="tab-count">{{ jdRecords.length }}</span>
      </button>
      <button
        class="tab"
        :class="{ active: activeTab === 'full' }"
        @click="activeTab = 'full'"
      >
        全维练习
        <span class="tab-count">{{ fullRecords.length }}</span>
      </button>
    </div>

    <!-- 岗位模拟 Tab -->
    <template v-if="activeTab === 'jd'">
      <div v-if="jdRecords.length === 0" class="empty">暂无岗位模拟记录</div>
      <div
        v-for="rec in jdRecords"
        :key="rec.id"
        class="history-item"
        :class="{ active: rec.id === activeId }"
        @click="$emit('select', rec.id)"
      >
        <div class="hi-top">
          <span class="hi-date">{{ rec.date?.slice(5, 16) || '' }}</span>
          <span class="hi-score" :class="scoreClass(rec.overall_score)">
            {{ Math.round(rec.overall_score) }}
          </span>
        </div>
        <div class="hi-jd">{{ rec.jd_preview || '' }}</div>
        <div class="hi-verdict" :class="verdictClass(rec.final_verdict)">
          {{ rec.final_verdict || '' }}
        </div>
      </div>
    </template>

    <!-- 全维练习 Tab -->
    <template v-if="activeTab === 'full'">
      <div v-if="fullRecords.length === 0" class="empty">暂无全维练习记录</div>
      <div
        v-for="rec in fullRecords"
        :key="rec.id"
        class="history-item"
        :class="{ active: rec.id === activeId }"
        @click="$emit('select', rec.id)"
      >
        <div class="hi-top">
          <span class="hi-date">{{ rec.date?.slice(5, 16) || '' }}</span>
          <span class="hi-questions">{{ rec.num_questions }}题</span>
        </div>
        <div class="hi-tag">🎯 全维练习</div>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref } from 'vue'

const props = defineProps(['jdRecords', 'fullRecords', 'activeId'])
defineEmits(['select'])

const activeTab = ref('jd')

function scoreClass(score) {
  if (score >= 80) return 'high'
  if (score >= 60) return 'mid'
  return 'low'
}

function verdictClass(v) {
  if (!v) return ''
  if (v.includes('通过')) return 'pass'
  if (v.includes('待定')) return 'hold'
  return 'fail'
}
</script>

<style scoped>
.history-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.sidebar-title {
  font-size: 12px;
  font-weight: 700;
  color: #9aa0a8;
  text-transform: uppercase;
  letter-spacing: 1px;
  padding-bottom: 6px;
}

.tabs {
  display: flex;
  gap: 4px;
  margin-bottom: 4px;
}

.tab {
  flex: 1;
  padding: 5px 8px;
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 6px;
  background: transparent;
  color: #9aa0a8;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
}

.tab:hover {
  background: rgba(255,255,255,0.03);
  color: #e8eaed;
}

.tab.active {
  background: rgba(79,136,255,0.08);
  border-color: rgba(79,136,255,0.15);
  color: #6b9aff;
}

.tab-count {
  font-size: 10px;
  opacity: 0.6;
}

.empty {
  font-size: 12px;
  color: #5a6068;
  padding: 8px 0;
}

.history-item {
  padding: 8px 10px;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.15s;
  border: 1px solid transparent;
}

.history-item:hover {
  background: rgba(255,255,255,0.03);
}

.history-item.active {
  background: rgba(79,136,255,0.08);
  border-color: rgba(79,136,255,0.15);
}

.hi-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.hi-date {
  font-size: 12px;
  color: #9aa0a8;
}

.hi-score {
  font-size: 14px;
  font-weight: 800;
}

.hi-score.high { color: #81c784; }
.hi-score.mid  { color: #ffb74d; }
.hi-score.low  { color: #e57373; }

.hi-questions {
  font-size: 12px;
  color: #9aa0a8;
}

.hi-tag {
  font-size: 11px;
  color: #ffd700;
  margin-top: 2px;
}

.hi-jd {
  font-size: 11px;
  color: #5a6068;
  margin-top: 2px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.hi-verdict {
  font-size: 10px;
  margin-top: 2px;
}

.hi-verdict.pass { color: #81c784; }
.hi-verdict.hold { color: #ffb74d; }
.hi-verdict.fail { color: #e57373; }
</style>
