<template>
  <div class="category-detail">
    <button class="back-btn" @click="$emit('back')">← 返回知识图谱</button>

    <div class="cd-header">
      <span class="cd-icon">{{ icon }}</span>
      <span class="cd-name">{{ name }}</span>
    </div>

    <!-- 知识体系路线图 -->
    <div v-if="roadmap.levels?.length" class="roadmap">
      <div class="roadmap-title">📚 学习路线</div>
      <div
        v-for="level in roadmap.levels"
        :key="level.level"
        class="roadmap-level"
      >
        <div class="level-label">L{{ level.level }} {{ level.title }}</div>
        <div class="level-nodes">
          <div
            v-for="node in level.nodes"
            :key="node.id"
            class="road-node"
          >
            <div class="node-name">{{ node.name }}</div>
            <div v-if="node.children?.length" class="node-children">
              <span v-for="(child, ci) in node.children" :key="child" class="node-child">
                {{ child }}<span v-if="ci < node.children.length - 1" class="child-sep"> · </span>
              </span>
            </div>
            <div v-if="node.depends_on?.length" class="node-depends">
              ← {{ node.depends_on.join(', ') }}
            </div>
          </div>
        </div>
        <div v-if="level.level < 4" class="level-arrow">↓</div>
      </div>
    </div>

    <div class="search-box">
      <input
        v-model="searchQuery"
        type="text"
        placeholder="搜索该类目下的题目..."
        class="search-input"
        @input="doSearch"
      />
    </div>

    <div class="question-count">{{ filteredQuestions.length }} 道题</div>

    <div v-if="filteredQuestions.length === 0" class="empty">
      {{ searchQuery ? '没有找到匹配的题目' : '该类目暂无题目' }}
    </div>

    <div v-for="q in filteredQuestions" :key="q.id" class="q-item">
      <div class="q-header" @click="toggle(q.id)">
        <span class="q-text">{{ q.question }}</span>
        <span class="q-toggle">{{ expanded[q.id] ? '▼' : '▶' }}</span>
      </div>
      <div v-if="expanded[q.id]" class="q-body">
        <div class="q-label" v-if="q.asked">✅ 已出过</div>
        <div class="q-answer" v-if="q.answer">{{ q.answer }}</div>
        <div class="q-no-answer" v-else>暂无参考答案</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'

const props = defineProps(['name', 'icon'])
defineEmits(['back'])

const questions = ref([])
const searchQuery = ref('')
const expanded = ref({})
const roadmap = ref({})

onMounted(async () => {
  try {
    const [qResp, rResp] = await Promise.all([
      fetch(`/api/categories/${encodeURIComponent(props.name)}/questions`),
      fetch(`/api/categories/${encodeURIComponent(props.name)}/roadmap`),
    ])
    if (qResp.ok) questions.value = await qResp.json()
    if (rResp.ok) roadmap.value = await rResp.json()
  } catch (e) {
    console.warn('加载失败:', e)
  }
})

const filteredQuestions = computed(() => {
  if (!searchQuery.value.trim()) return questions.value
  const kw = searchQuery.value.toLowerCase().trim()
  return questions.value.filter(q => q.question.toLowerCase().includes(kw))
})

function doSearch() {}

function toggle(id) {
  expanded.value[id] = !expanded.value[id]
}
</script>

<style scoped>
.category-detail {
  display: flex;
  flex-direction: column;
  gap: 12px;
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
.back-btn:hover { background: rgba(79,136,255,0.06); }

.cd-header {
  display: flex;
  align-items: center;
  gap: 8px;
}
.cd-icon { font-size: 28px; }
.cd-name { font-size: 18px; font-weight: 800; color: #e8eaed; }

/* ── 路线图 ── */
.roadmap {
  background: rgba(10,14,28,0.4);
  border: 1px solid rgba(255,255,255,0.04);
  border-radius: 10px;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.roadmap-title {
  font-size: 14px;
  font-weight: 700;
  color: #ffd700;
}
.roadmap-level {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}
.level-label {
  font-size: 11px;
  font-weight: 600;
  color: #9aa0a8;
  text-transform: uppercase;
  letter-spacing: 1px;
  align-self: flex-start;
}
.level-nodes {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
}
.road-node {
  background: rgba(79,136,255,0.06);
  border: 1px solid rgba(79,136,255,0.12);
  border-radius: 8px;
  padding: 8px 12px;
  min-width: 100px;
  text-align: center;
}
.node-name {
  font-size: 12px;
  font-weight: 600;
  color: #e8eaed;
}
.node-children {
  font-size: 10px;
  color: #5a6068;
  margin-top: 2px;
}
.node-child { color: #5a6068; }
.child-sep { color: #3a4048; }
.node-depends {
  font-size: 9px;
  color: #6b9aff;
  margin-top: 2px;
}
.level-arrow {
  font-size: 16px;
  color: #3a4048;
}

/* ── 搜索 ── */
.search-box { width: 100%; }
.search-input {
  width: 100%;
  padding: 10px 14px;
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 8px;
  background: rgba(15,20,35,0.6);
  color: #e8eaed;
  font-size: 14px;
  outline: none;
  transition: border-color 0.15s;
}
.search-input:focus { border-color: rgba(79,136,255,0.4); }
.search-input::placeholder { color: #5a6068; }

.question-count {
  font-size: 12px;
  color: #9aa0a8;
}
.empty {
  font-size: 13px;
  color: #5a6068;
  padding: 20px 0;
  text-align: center;
}

/* ── 题目列表 ── */
.q-item {
  background: rgba(10,14,28,0.3);
  border: 1px solid rgba(255,255,255,0.04);
  border-radius: 8px;
  overflow: hidden;
}
.q-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  padding: 12px;
  cursor: pointer;
  transition: background 0.15s;
}
.q-header:hover { background: rgba(79,136,255,0.03); }
.q-text {
  font-size: 13px;
  line-height: 1.5;
  color: #e8eaed;
  flex: 1;
}
.q-toggle {
  font-size: 10px;
  color: #5a6068;
  flex-shrink: 0;
  margin-top: 3px;
}
.q-body {
  padding: 0 12px 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.q-label { font-size: 11px; color: #81c784; }
.q-answer {
  font-size: 12px;
  line-height: 1.6;
  color: #9aa0a8;
  white-space: pre-wrap;
}
.q-no-answer {
  font-size: 12px;
  color: #5a6068;
  font-style: italic;
}
</style>
