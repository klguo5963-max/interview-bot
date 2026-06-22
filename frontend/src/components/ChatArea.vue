<template>
  <div class="chat" ref="chatEl">
    <div
      v-for="(msg, i) in messages"
      :key="i"
      class="msg"
      :class="msg.type"
    >
      <!-- status -->
      <div v-if="msg.type === 'status'" class="status-line">
        {{ msg.content }}
      </div>

      <!-- error -->
      <div v-else-if="msg.type === 'error'" class="error-line">
        ❌ {{ msg.content }}
      </div>

      <!-- intro -->
      <div v-else-if="msg.type === 'intro'" class="bubble interviewer">
        <div class="bubble-label">👋 面试官</div>
        <div class="bubble-text">{{ msg.content }}</div>
      </div>

      <!-- question / follow_up -->
      <div v-else-if="msg.type === 'question' || msg.type === 'follow_up'" class="bubble interviewer">
        <div class="bubble-label">
          {{ msg.type === 'follow_up' ? '🔍 追问' : '💼 面试官' }}
        </div>
        <div class="bubble-text">
          <span v-if="msg.type === 'question' && showTypeBadge(msg.content)" :class="'qtype-badge ' + getQType(msg.content)">{{ getQTypeLabel(msg.content) }}</span>
          <span v-if="msg.type === 'question' && showPriorityBadge(msg.content)" :class="'priority-badge ' + getPriority(msg.content)">{{ getPriority(msg.content) }}</span>
          {{ cleanPrefix(msg.content) }}
        </div>
      </div>

      <!-- answer -->
      <div v-else-if="msg.type === 'answer'" class="bubble user">
        <div class="bubble-label">💬 我</div>
        <div class="bubble-text">{{ msg.content }}</div>
      </div>

      <!-- evaluation -->
      <div v-else-if="msg.type === 'evaluation'" class="eval-card">
        <div class="eval-header">
          <span class="score">⭐ {{ msg.data.score }}/5</span>
        </div>
        <div class="eval-row" v-if="msg.data.highlights">
          <span class="eval-label">✅ 亮点</span>
          <span>{{ msg.data.highlights }}</span>
        </div>
        <div class="eval-row" v-if="msg.data.missing_points">
          <span class="eval-label">💡 可补充</span>
          <span>{{ msg.data.missing_points }}</span>
        </div>
        <div class="eval-row" v-if="msg.data.improvement">
          <span class="eval-label">📈 改进</span>
          <span>{{ msg.data.improvement }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, nextTick } from 'vue'

const props = defineProps(['messages'])

function showTypeBadge(text) {
  return /^\[项目\]/.test(text) || /^\[基础\]/.test(text)
}
function getQType(text) {
  return text.startsWith('[项目]') ? 'project' : 'basic'
}
function getQTypeLabel(text) {
  return text.startsWith('[项目]') ? '项目' : '基础'
}
function showPriorityBadge(text) {
  return /^\[(?:项目|基础)\]\s*\[P[012]\]/.test(text) || /^\[P[012]\]/.test(text)
}
function getPriority(text) {
  const m = text.match(/\[(P[012])\]/)
  return m ? m[1] : ''
}
function cleanPrefix(text) {
  return text.replace(/^\[(?:项目|基础)\]\s*\[P[012]\]\s*/, '').replace(/^\[P[012]\]\s*/, '').replace(/^\[(?:项目|基础)\]\s*/, '')
}
const chatEl = ref(null)

watch(() => props.messages?.length, async () => {
  await nextTick()
  if (chatEl.value) {
    chatEl.value.scrollTop = chatEl.value.scrollHeight
  }
})
</script>

<style scoped>
.chat {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 4px 0;
  max-height: 60vh;
}

.chat::-webkit-scrollbar { display: none; }

.status-line {
  font-size: 12px;
  color: #6b9aff;
  text-align: center;
  padding: 4px 0;
}

.error-line {
  font-size: 13px;
  color: #e53935;
  text-align: center;
  padding: 4px 0;
  background: rgba(229,57,53,0.08);
  border-radius: 6px;
}

.bubble {
  max-width: 85%;
  padding: 10px 14px;
  border-radius: 10px;
  background: rgba(255,255,255,0.04);
  border: 1px solid rgba(255,255,255,0.06);
}

.bubble.interviewer {
  align-self: flex-start;
  background: rgba(79,136,255,0.06);
  border-color: rgba(79,136,255,0.12);
}

.bubble.user {
  align-self: flex-end;
  background: rgba(67,160,71,0.06);
  border-color: rgba(67,160,71,0.12);
}

.bubble-label {
  font-size: 11px;
  font-weight: 700;
  color: #9aa0a8;
  margin-bottom: 4px;
}

.priority-badge {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 3px;
  font-weight: 700;
  margin-right: 6px;
  vertical-align: middle;
}
.priority-badge.P0 { color: #f44336; background: rgba(244,67,54,0.12); }
.priority-badge.P1 { color: #ff9800; background: rgba(255,152,0,0.12); }
.priority-badge.P2 { color: #4caf50; background: rgba(76,175,80,0.12); }

.qtype-badge {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 3px;
  font-weight: 700;
  margin-right: 4px;
  vertical-align: middle;
}
.qtype-badge.project { color: #42a5f5; background: rgba(66,165,245,0.12); }
.qtype-badge.basic { color: #78909c; background: rgba(120,144,156,0.12); }

.bubble-text {
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
}

.eval-card {
  background: rgba(255,215,0,0.04);
  border: 1px solid rgba(255,215,0,0.1);
  border-radius: 10px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.eval-header {
  display: flex;
  align-items: center;
  gap: 8px;
}

.score {
  font-size: 18px;
  font-weight: 800;
  color: #ffd700;
}

.eval-row {
  font-size: 13px;
  line-height: 1.5;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.eval-label {
  font-weight: 600;
  font-size: 12px;
  color: #9aa0a8;
}
</style>
