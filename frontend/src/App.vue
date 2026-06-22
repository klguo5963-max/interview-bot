<template>
  <div class="app">
    <header class="header">
      <h1 class="logo" @click="goHome">🎯 AI 面试助手</h1>
      <span class="tag" :class="phase">{{ statusText }}</span>
    </header>

    <div class="body">
      <!-- 断点续面弹窗 -->
      <div v-if="showResumeDialog" class="resume-overlay">
        <div class="resume-dialog">
          <div class="resume-icon">🔌</div>
          <div class="resume-title">检测到未完成的面试</div>
          <div class="resume-info">
            上次面试进行到第 {{ (pendingSession?.current_index || 0) + 1 }} / {{ displayTotal }} 题
            <span v-if="pendingSession?.mode === 'full'">（全维练习·{{ pendingSession?.category }}）</span>
            <span v-else>（岗位模拟）</span>
          </div>
          <div class="resume-btns">
            <button class="btn resume-btn" @click="handleResume">继续面试</button>
            <button class="btn cancel-btn" @click="showResumeDialog = false; reset()">重新开始</button>
          </div>
        </div>
      </div>

      <!-- 左侧边栏 -->
      <aside class="sidebar">
        <div class="sidebar-scroll">
          <HistoryList
            :jdRecords="jdHistory"
            :fullRecords="fullHistory"
            :activeId="selectedHistoryId"
            @select="handleSelectHistory"
          />
        </div>
        <div class="sidebar-footer">
          <div class="sidebar-divider"></div>
          <button class="sidebar-btn" :class="{ active: viewingBank }" @click="toggleBank">
            📚 题库
          </button>
          <button class="sidebar-btn" :class="{ active: viewingMap }" @click="toggleMap">
            🧠 知识图谱
          </button>
          <button class="sidebar-btn" :class="{ active: viewingRoadmap }" @click="toggleRoadmap">
            🗺️ 技术路线图
          </button>
        </div>
      </aside>

      <!-- 右侧主内容 -->
      <main class="main">
        <!-- 题库 -->
        <QuestionBank v-if="viewingBank" />


        <!-- 知识图谱 -->
        <KnowledgeMap
          v-else-if="viewingMap && !selectedCategory"
          ref="knowledgeMapRef"
          @selectCategory="handleSelectCategory"
        />

        <!-- 技术路线图 -->
        <RoadmapView v-else-if="viewingRoadmap" />

        <!-- 类目详情 -->
        <CategoryDetail
          v-else-if="viewingMap && selectedCategory"
          :name="selectedCategory"
          :icon="selectedCategoryIcon"
          @back="handleBackCategory"
        />

        <!-- 历史详情 -->
        <HistoryDetail
          v-else-if="selectedHistoryId && historyRecord"
          :record="historyRecord"
          @back="handleBackHistory"
        />

        <!-- 正常面试流程 -->
        <template v-else>
          <ConfigPanel
            v-if="phase === 'idle'"
            :loading="starting"
            @start="handleStart"
          />

          <div v-if="phase !== 'idle'" class="main-content">
            <div class="progress-indicator" v-if="totalQuestions > 0 && phase === 'question'">
              <span class="progress-text">第 {{ currentIndex }} / {{ totalQuestions }} 题</span>
              <div class="progress-track">
                <div class="progress-fill" :style="{ width: (currentIndex / totalQuestions * 100) + '%' }"></div>
              </div>
            </div>
            <ChatArea :messages="messages" />
            <div v-if="isAwaitingAnswer" class="input-area">
              <textarea
                v-model="answerText"
                :disabled="submitting"
                placeholder="输入你的回答… (Ctrl+Enter / Alt+Enter 发送)"
                rows="2"
                @keydown.enter.ctrl="handleSend"
                @keydown.enter.alt="handleSend"
              ></textarea>
              <div v-if="showAnswer && hasReferenceAnswer" class="ref-answer-panel">
                <div class="ref-answer-label">📖 参考答案</div>
                <div class="ref-answer-content">{{ getReferenceAnswer(currentIndex) }}</div>
              </div>
              <div class="btn-row">
                <button
                  v-if="!showAnswer && currentMode !== 'jd'"
                  class="action-btn view-answer-btn"
                  :disabled="!hasReferenceAnswer"
                  @click="toggleReferenceAnswer"
                >
                  {{ refAnswerLoading ? '⏳ 生成中…' : '🔍 查看答案' }}
                </button>
                <button
                  v-else-if="showAnswer && currentMode !== 'jd'"
                  class="action-btn use-answer-btn"
                  @click="submitReferenceAnswer"
                >
                  ✅ 用此答案作答
                </button>
                <button class="action-btn send-btn" :disabled="submitting || !answerText.trim()" @click="handleSend">
                  {{ submitting ? '⏳ 发送中…' : '📤 发送' }}
                </button>
                <button class="action-btn stop-btn" :disabled="submitting" @click="handleStop">
                  🛑 停止
                </button>
              </div>
            </div>
            <div v-if="phase === 'done' && !report" class="restart-area">
              <button class="btn" @click="handleRestart">🔄 再来一次</button>
            </div>
          </div>

          <ReportPanel v-if="report" :report="report" />
        </template>
      </main>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useInterview } from './composables/useInterview.js'
import ConfigPanel from './components/ConfigPanel.vue'
import ChatArea from './components/ChatArea.vue'
import ReportPanel from './components/ReportPanel.vue'
import HistoryList from './components/HistoryList.vue'
import HistoryDetail from './components/HistoryDetail.vue'
import QuestionBank from './components/QuestionBank.vue'
import KnowledgeMap from './components/KnowledgeMap.vue'
import RoadmapView from './components/RoadmapView.vue'
import CategoryDetail from './components/CategoryDetail.vue'

const {
  phase, sessionId, messages, report, isAwaitingAnswer,
  currentIndex, totalQuestions,
  referenceAnswers, getReferenceAnswer,
  historyRecords, jdHistory, fullHistory, refreshHistory,
  start, resume, submitAnswer, reset, stopInterview, checkPending,
} = useInterview()

const starting = ref(false)
const submitting = ref(false)
const answerText = ref('')
const showAnswer = ref(false)          // v0.23: 是否已展开参考答案
const refAnswerLoading = ref(true)     // v0.23: 参考答案是否正在生成
const currentMode = ref('')            // 当前面试模式: 'jd' | 'full'

// v0.23: 检测当前题是否有参考答案
const hasReferenceAnswer = computed(() => {
  if (currentIndex.value === undefined || currentIndex.value === null) return false
  // 用 currentIndex 作为 key（全维模式 display_index = asked_before + qi + 1）
  return !!getReferenceAnswer(currentIndex.value)
})

const selectedHistoryId = ref(null)
const historyRecord = ref(null)
const viewingBank = ref(false)
const weaknessPanelRef = ref(null)
const viewingMap = ref(false)
const viewingRoadmap = ref(false)
const knowledgeMapRef = ref(null)
const selectedCategory = ref(null)
const selectedCategoryIcon = ref('')
const showResumeDialog = ref(false)
const pendingSession = ref(null)

const statusText = computed(() => {
  const map = {
    idle: '待开始',
    connecting: '连接中…',
    question: '面试中',
    done: '已完成',
  }
  return map[phase.value] || ''
})

const displayTotal = computed(() => {
  if (pendingSession.value?.mode === 'full' && pendingSession.value?.category_total) {
    return pendingSession.value.category_total
  }
  return pendingSession.value?.num_questions || '?'
})

onMounted(async () => {
  refreshHistory()
  // 检测是否有未完成面试
  const p = await checkPending()
  if (p) {
    pendingSession.value = p
    showResumeDialog.value = true
  }
})

// v0.23: 监测题目切换 → 重置参考答案状态
watch(currentIndex, () => {
  showAnswer.value = false
  refAnswerLoading.value = true
})

// v0.23: 监测参考答案到达 → 取消 loading
watch(referenceAnswers, (answers) => {
  if (currentIndex.value !== undefined && answers[currentIndex.value]) {
    refAnswerLoading.value = false
  }
}, { deep: true })

function toggleBank() {
  viewingBank.value = !viewingBank.value
  if (viewingBank.value) {
    selectedHistoryId.value = null
    historyRecord.value = null
    viewingMap.value = false
  }
}

function toggleWeakness() {
  viewingWeakness.value = !viewingWeakness.value
  if (viewingWeakness.value) {
    selectedHistoryId.value = null
    historyRecord.value = null
    viewingBank.value = false
    viewingMap.value = false
    setTimeout(() => weaknessPanelRef.value?.refresh(), 100)
  }
}

function toggleMap() {
  viewingMap.value = !viewingMap.value
  if (viewingMap.value) {
    viewingRoadmap.value = false
    selectedHistoryId.value = null
    historyRecord.value = null
    viewingBank.value = false
    selectedCategory.value = null
  }
}

function toggleRoadmap() {
  viewingRoadmap.value = !viewingRoadmap.value
  if (viewingRoadmap.value) {
    viewingMap.value = false
    selectedHistoryId.value = null
    historyRecord.value = null
    viewingBank.value = false
    selectedCategory.value = null
  }
}

function handleSelectCategory(name) {
  selectedCategory.value = name
}

function handleBackCategory() {
  selectedCategory.value = null
}

async function handleStart({ mode, resume, jd, category }) {
  viewingBank.value = false
  viewingMap.value = false
  selectedHistoryId.value = null
  historyRecord.value = null
  currentMode.value = mode
  starting.value = true
  await start(resume, jd, 10, mode, category)
  starting.value = false
}

async function handleStop() {
  await stopInterview()
}

// v0.23: 展开/收起参考答案
function toggleReferenceAnswer() {
  showAnswer.value = true
}

// v0.23: 用参考答案作为回答提交
async function submitReferenceAnswer() {
  const answer = getReferenceAnswer(currentIndex.value)
  if (!answer) return
  submitting.value = true
  await submitAnswer(answer)
  answerText.value = ''
  submitting.value = false
  showAnswer.value = false
}

async function handleSend() {
  if (submitting.value || !answerText.value.trim()) return
  submitting.value = true
  await submitAnswer(answerText.value.trim())
  answerText.value = ''
  submitting.value = false
}

function handleRestart() {
  reset()
  selectedHistoryId.value = null
  historyRecord.value = null
}

async function handleSelectHistory(id) {
  viewingBank.value = false
  viewingMap.value = false
  selectedHistoryId.value = id
  historyRecord.value = null
  try {
    const resp = await fetch(`/api/history/${id}`)
    if (resp.ok) historyRecord.value = await resp.json()
  } catch (e) {
    console.warn('加载历史详情失败:', e)
  }
}

function handleBackHistory() {
  selectedHistoryId.value = null
  historyRecord.value = null
}

async function handleResume() {
  showResumeDialog.value = false
  if (pendingSession.value) {
    currentMode.value = pendingSession.value.mode || 'jd'
    await resume(pendingSession.value.session_id)
  }
}

function goHome() {
  viewingBank.value = false
  viewingMap.value = false
  selectedHistoryId.value = null
  historyRecord.value = null
}
</script>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }

body {
  background: #080b16;
  color: #e8eaed;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans SC", sans-serif;
}

.app {
  display: flex;
  flex-direction: column;
  height: 100dvh;
  background: #080b16;
}

.header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 20px;
  border-bottom: 1px solid rgba(255,255,255,0.06);
  flex-shrink: 0;
}

.header h1 {
  font-size: 18px;
  font-weight: 800;
  color: #ffd700;
  letter-spacing: 2px;
}

.logo { cursor: pointer; }
.logo:hover { opacity: 0.8; }

.tag {
  font-size: 11px;
  padding: 2px 10px;
  border-radius: 10px;
  background: rgba(74,144,226,0.12);
  color: #6b9aff;
}

.tag.connecting { background: rgba(255,215,0,0.12); color: #ffd700; }
.tag.question { background: rgba(74,144,226,0.12); color: #6b9aff; }
.tag.done { background: rgba(67,160,71,0.12); color: #81c784; }

.body {
  flex: 1;
  display: flex;
  overflow: hidden;
}

.sidebar {
  width: 260px;
  flex-shrink: 0;
  background: #0a0e1c;
  border-right: 1px solid rgba(255,255,255,0.04);
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 0;
  overflow: hidden;
}

.sidebar-scroll {
  flex: 1;
  overflow-y: auto;
  min-height: 0;
}

.sidebar-scroll::-webkit-scrollbar { display: none; }

.sidebar-footer {
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.sidebar::-webkit-scrollbar { display: none; }

.sidebar-divider {
  height: 1px;
  background: rgba(255,255,255,0.04);
  margin: 8px 0;
}

.sidebar-btn {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: #9aa0a8;
  font-size: 13px;
  text-align: left;
  cursor: pointer;
  transition: all 0.15s;
}

.sidebar-btn:hover {
  background: rgba(255,255,255,0.03);
  color: #e8eaed;
}

.sidebar-btn.active {
  background: rgba(79,136,255,0.08);
  border-color: rgba(79,136,255,0.15);
  color: #6b9aff;
}

.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  padding: 16px 24px;
  overflow-y: auto;
  min-width: 0;
}

.main-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.progress-indicator {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-bottom: 4px;
}
.progress-text {
  font-size: 12px;
  color: #9aa0a8;
  font-weight: 600;
  text-align: center;
}
.progress-track {
  height: 4px;
  background: rgba(255,255,255,0.06);
  border-radius: 2px;
  overflow: hidden;
}
.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #1e88e5, #42a5f5);
  border-radius: 2px;
  transition: width 0.3s ease;
}

.restart-area {
  text-align: center;
  padding: 20px 0;
}

.input-area {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid rgba(255,255,255,0.06);
}

.input-area textarea {
  width: 100%;
  background: rgba(0,0,0,0.25);
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 8px;
  color: #e8eaed;
  font-size: 14px;
  padding: 10px 12px;
  font-family: inherit;
  resize: none;
}

.input-area textarea:focus {
  outline: none;
  border-color: rgba(79,136,255,0.4);
}

.btn-row {
  display: flex;
  gap: 8px;
}

.action-btn {
  flex: 1;
  padding: 10px 0;
  border: none;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.2s;
  text-align: center;
}

.send-btn {
  background: linear-gradient(135deg, #1e88e5, #1976d2);
  color: #fff;
}

.stop-btn {
  background: rgba(229,115,115,0.15);
  color: #e57373;
  border: 1px solid rgba(229,115,115,0.3);
}

/* v0.23: 查看答案按钮 */
.view-answer-btn {
  background: rgba(255,215,0,0.12);
  color: #ffd700;
  border: 1px solid rgba(255,215,0,0.15);
}

/* v0.23: 用此答案作答按钮 */
.use-answer-btn {
  background: rgba(67,160,71,0.15);
  color: #81c784;
  border: 1px solid rgba(67,160,71,0.3);
}

/* v0.23: 参考答案展示面板 */
.ref-answer-panel {
  background: rgba(255,215,0,0.04);
  border: 1px solid rgba(255,215,0,0.1);
  border-radius: 10px;
  padding: 12px 14px;
  margin-bottom: 4px;
}
.ref-answer-label {
  font-size: 12px;
  font-weight: 700;
  color: #ffd700;
  margin-bottom: 6px;
}
.ref-answer-content {
  font-size: 14px;
  line-height: 1.7;
  white-space: pre-wrap;
  color: #e0e0e0;
}

.action-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.action-btn:hover:not(:disabled) { opacity: 0.85; }

.btn {
  padding: 10px 28px;
  border: none;
  border-radius: 8px;
  background: linear-gradient(135deg, #1e88e5, #1976d2);
  color: #fff;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  transition: opacity 0.2s;
}

.btn:hover { opacity: 0.85; }
.btn:disabled { opacity: 0.4; cursor: not-allowed; }

.resume-overlay {
  position: fixed;
  inset: 0;
  background: rgba(0,0,0,0.6);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.resume-dialog {
  background: #0a0e1c;
  border: 1px solid rgba(79,136,255,0.2);
  border-radius: 12px;
  padding: 28px 32px;
  text-align: center;
  max-width: 360px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.resume-icon { font-size: 36px; }
.resume-title { font-size: 16px; font-weight: 700; color: #e8eaed; }
.resume-info { font-size: 13px; color: #9aa0a8; }
.resume-btns { display: flex; gap: 8px; justify-content: center; margin-top: 8px; }
.resume-btn { background: linear-gradient(135deg, #1e88e5, #1976d2); }
.cancel-btn { background: rgba(255,255,255,0.06); color: #9aa0a8; border: 1px solid rgba(255,255,255,0.08); }

@media (max-width: 800px) {
  .sidebar { display: none; }
  .main { padding: 12px 16px; }
}
</style>
