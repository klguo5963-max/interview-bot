<template>
  <div class="roadmap-layout"
    ref="layoutRef"
    @mousemove="onMouseMove"
    @mouseup="onMouseUp"
    @mouseleave="onMouseUp"
  >
    <!-- 左：路线图表 -->
    <div class="rm-left" :class="{ full: rightMode === 'empty' }" :style="leftStyle">
      <div class="rm-header">
        <div class="rm-title">🗺️ 技术路线图</div>
        <div class="rm-subtitle">{{ totalQuestions }} 道题</div>
      </div>

      <div class="roadmap-list">
        <div
          v-for="rm in roadmaps"
          :key="rm.id"
          class="roadmap-card"
          :class="{ expanded: expandedId === rm.id, active: rightMode !== 'empty' && activeRoadmapId === rm.id }"
        >
          <div class="card-header" @click="selectRoadmap(rm)">
            <span class="card-name">{{ rm.name }}</span>
            <span class="card-count">{{ rm.total_questions }}题</span>
            <span class="expand-icon" @click.stop="toggleExpand(rm.id)">{{ expandedId === rm.id ? '▼' : '▶' }}</span>
          </div>

          <div v-if="expandedId === rm.id">
            <!-- 视图切换 -->
            <div class="view-toggle">
              <button :class="{ active: viewMode === 'list' }" @click="viewMode = 'list'">📋 列表</button>
              <button :class="{ active: viewMode === 'timeline' }" @click="viewMode = 'timeline'">📊 时间线</button>
            </div>

            <!-- 列表视图 -->
            <div v-if="viewMode === 'list'" class="node-list">
            <div
              v-for="node in rm.nodes"
              :key="node.name"
              class="node-item"
              :class="{ active: rightMode === 'node' && activeNodeKey === rm.id + '||' + node.name }"
              @click="selectNode(rm, node)"
            >
              <span class="node-time" v-if="node.timeline">{{ node.timeline }}</span>
              <span class="node-name">{{ node.name }}</span>
              <span class="node-count">{{ node.question_count }}题</span>
            </div>
            </div>

            <!-- 时间线视图 -->
            <div v-else class="timeline-canvas" ref="timelineRef">
              <svg :width="timelineSvgWidth" :height="timelineSvgHeight">
                <!-- 年份轴线 -->
                <line x1="50" y1="36" :x2="timelineSvgWidth - 20" y2="36" stroke="rgba(255,255,255,0.08)" stroke-width="1" />
                <!-- 年份标签 + 刻度 -->
                <template v-for="col in timelineColumns" :key="col.year">
                  <text :x="col.x + col.width / 2" y="22" text-anchor="middle" fill="#5a6068" font-size="11">{{ col.label }}</text>
                  <line :x1="col.x + col.width / 2" y1="30" :x2="col.x + col.width / 2" y2="42" stroke="rgba(255,255,255,0.1)" stroke-width="1" />
                </template>
                <!-- 节点 -->
                <g v-for="node in timelineNodes" :key="node.name"
                  class="tl-node-group"
                  :class="{ active: rightMode === 'card' && activeNodeKey === node._roadmapId + '||' + node.name }"
                  @click="selectTimelineNode(node)"
                >
                  <rect :x="node.x" :y="node.y" width="96" height="28" rx="5"
                    class="tl-node-rect" />
                  <text :x="node.x + 8" :y="node.y + 18" fill="#e8eaed" font-size="11"
                    class="tl-node-text">{{ truncateName(node.name) }}</text>
                  <title>{{ node.name }} ({{ node.timeline }}) · {{ node.question_count }}题</title>
                </g>
                <!-- 演进箭头 -->
                <template v-for="edge in timelineEdges" :key="edge.source + '→' + edge.target">
                  <path :d="edge.path" fill="none" stroke="rgba(107,154,255,0.25)" stroke-width="1.3"
                    marker-end="url(#arrowBlue)" />
                </template>
                <defs>
                  <marker id="arrowBlue" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
                    <polygon points="0 0, 8 3, 0 6" fill="rgba(107,154,255,0.4)" />
                  </marker>
                </defs>
              </svg>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 可拖拽分割线 -->
    <div
      v-if="rightMode !== 'empty'"
      class="divider"
      @mousedown="onDividerDown"
    ></div>

    <!-- 右：文档/题目详情 -->
    <div class="rm-right" v-if="rightMode !== 'empty'" :style="rightStyle">
      <div class="card-toolbar">
        <span class="card-title">{{ rightTitle }}</span>
        <button class="card-close" @click="closeRight">✕</button>
      </div>

      <!-- 模式 A：主线完整文档 -->
      <div v-if="rightMode === 'roadmap'" class="card-body" v-html="renderedRoadmap"></div>

      <!-- 模式 B：技术节点题目 -->
      <div v-else-if="rightMode === 'node'" class="node-questions">
        <div
          v-for="q in nodeQuestions"
          :key="q.id"
          class="q-item"
          @click="toggleAnswer(q.id)"
        >
          <div class="q-header">
            <span class="q-num">{{ qIndex(q) }}.</span>
            <span class="q-text">{{ q.question }}</span>
            <span class="q-toggle">{{ expandedQid === q.id ? '▲' : '▼' }}</span>
          </div>
          <div v-if="expandedQid === q.id" class="q-answer">{{ q.answer || '(暂无答案)' }}</div>
        </div>
        <div v-if="nodeQuestions.length === 0" class="empty-note">该节点暂无关联题目</div>
      </div>

      <!-- 模式 C：知识点卡片 + 题目（v0.24） -->
      <div v-else-if="rightMode === 'card'" class="card-body-wrap">
        <div class="card-body" v-html="renderedCard"></div>
        <div class="card-divider" v-if="nodeQuestions.length > 0">关联题目</div>
        <div class="node-questions" v-if="nodeQuestions.length > 0">
          <div
            v-for="q in nodeQuestions"
            :key="q.id"
            class="q-item"
            @click="toggleAnswer(q.id)"
          >
            <div class="q-header">
              <span class="q-num">{{ qIndex(q) }}.</span>
              <span class="q-text">{{ q.question }}</span>
              <span class="q-toggle">{{ expandedQid === q.id ? '▲' : '▼' }}</span>
            </div>
            <div v-if="expandedQid === q.id" class="q-answer">{{ q.answer || '(暂无答案)' }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 空状态 -->
    <div class="rm-right rm-right-empty" v-else>
      <div class="empty-hint">点击主线查看完整文档<br>点击节点查看对应题目</div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { marked } from 'marked'

const roadmaps = ref([])
const expandedId = ref(null)
const activeRoadmapId = ref(null)
const activeNodeKey = ref(null)

// 右侧面板状态
const rightMode = ref('empty')     // 'empty' | 'roadmap' | 'node'
const rightTitle = ref('')
const roadmapContent = ref('')     // 主线文档 markdown
const nodeQuestions = ref([])      // 节点题目列表
const cardContent = ref('')       // v0.24: 知识点卡片 markdown 内容
const expandedQid = ref(null)      // 当前展开答案的题目 ID
let questionsCache = {}            // 缓存 { roadmapId: [nodes...] }

// 可拖拽分割
const layoutRef = ref(null)
const leftRatio = ref(0.5)   // 左面板占比（右侧打开时）
const isDragging = ref(false)

// v0.24 时间线视图
const viewMode = ref('list')      // 'list' | 'timeline'
const timelineRef = ref(null)

const COL_GAP = 130    // 年份列最小宽度
const NODE_W = 96      // 节点卡片宽度
const NODE_H = 28      // 节点卡片高度
const ROW_GAP = 40     // 节点行间距
const LEFT_PAD = 56    // 左边距
const TOP_HEADER = 50  // 顶部保留给年份轴
const RIGHT_PAD = 20   // 右边距

function truncateName(name) {
  return name.length > 8 ? name.slice(0, 8) + '…' : name
}

const timelineColumns = computed(() => {
  const rm = roadmaps.value.find(r => r.id === expandedId.value)
  if (!rm || !rm.nodes) return []
  // 收集唯一年份
  const yearSet = new Map()
  for (const n of rm.nodes) {
    const y = (n.timeline || '').trim()
    if (!y) continue
    const short = y.length > 4 ? y.slice(0,4) + '-' + y.slice(-2) : y
    if (!yearSet.has(y)) yearSet.set(y, { year: y, short, count: 0 })
    yearSet.get(y).count++
  }
  let years = [...yearSet.values()]
  if (years.length === 0) return []
  years.sort()
  // 计算列宽
  const count = years.length
  const svgW = Math.max(count * COL_GAP + LEFT_PAD + RIGHT_PAD, 600)
  const colW = (svgW - LEFT_PAD - RIGHT_PAD) / count
  const cols = years.map((yr, i) => ({
    year: yr.year,
    label: yr.short,
    x: LEFT_PAD + i * colW,
    width: colW,
    count: yr.count,
  }))
  return cols
})

const timelineNodes = computed(() => {
  const cols = timelineColumns.value
  if (cols.length === 0) return []
  const rm = roadmaps.value.find(r => r.id === expandedId.value)
  if (!rm || !rm.nodes) return []
  // 按年份分桶
  const buckets = new Map()
  cols.forEach(c => buckets.set(c.year, []))
  for (const n of rm.nodes) {
    const y = (n.timeline || '').trim()
    if (!y || !buckets.has(y)) continue
    buckets.get(y).push({ ...n, _roadmapId: rm.id })
  }
  // 分配坐标
  const nodes = []
  cols.forEach(col => {
    const bucket = buckets.get(col.year)
    bucket.forEach((node, ri) => {
      nodes.push({
        ...node,
        x: col.x + (col.width - NODE_W) / 2,
        y: TOP_HEADER + ri * ROW_GAP,
      })
    })
  })
  return nodes
})

const timelineSvgWidth = computed(() => {
  const cols = timelineColumns.value
  if (cols.length === 0) return 600
  return cols.length * COL_GAP + LEFT_PAD + RIGHT_PAD
})

const timelineSvgHeight = computed(() => {
  const nodes = timelineNodes.value
  if (nodes.length === 0) return 100
  const maxRow = nodes.reduce((m, n) => Math.max(m, Math.floor((n.y - TOP_HEADER) / ROW_GAP) + 1), 0)
  return TOP_HEADER + maxRow * ROW_GAP + 20
})

const timelineEdges = computed(() => {
  const nodes = timelineNodes.value
  if (nodes.length === 0) return []
  const nameMap = new Map()
  nodes.forEach(n => nameMap.set(n.name, n))
  const edges = []
  for (const node of nodes) {
    const fromName = node.evolves_from
    if (!fromName) continue
    const source = nameMap.get(fromName)
    if (!source) continue
    const fromX = source.x + NODE_W
    const fromY = source.y + NODE_H / 2
    const toX = node.x
    const toY = node.y + NODE_H / 2
    if (source.x === node.x || Math.abs(source.x - node.x) < COL_GAP) {
      // 同列：L 形路径
      const midY = Math.max(fromY, toY) + 8
      edges.push({
        source: source.name,
        target: node.name,
        path: `M${fromX} ${fromY} L${fromX + 12} ${fromY} L${fromX + 12} ${midY} L${toX} ${midY} L${toX} ${toY}`,
      })
    } else {
      // 跨列：贝塞尔曲线
      const cx = (fromX + toX) / 2
      edges.push({
        source: source.name,
        target: node.name,
        path: `M${fromX} ${fromY} C${cx} ${fromY} ${cx} ${toY} ${toX} ${toY}`,
      })
    }
  }
  return edges
})

const leftStyle = computed(() => {
  if (rightMode.value === 'empty') return {}
  return { flex: leftRatio.value }
})

const rightStyle = computed(() => {
  if (rightMode.value === 'empty') return { display: 'none' }
  return { flex: 1 - leftRatio.value }
})

function onDividerDown(e) {
  isDragging.value = true
  e.preventDefault()
}

function onMouseMove(e) {
  if (!isDragging.value || !layoutRef.value) return
  const rect = layoutRef.value.getBoundingClientRect()
  const x = e.clientX - rect.left
  let ratio = x / rect.width
  ratio = Math.max(0.2, Math.min(0.8, ratio))  // 限制 20%-80%
  leftRatio.value = ratio
}

function onMouseUp() {
  isDragging.value = false
}

onMounted(async () => {
  try {
    const resp = await fetch('/api/roadmap')
    if (resp.ok) roadmaps.value = await resp.json()
  } catch (e) {
    console.warn('加载路线图失败:', e)
  }
})

const totalQuestions = computed(() =>
  roadmaps.value.reduce((s, r) => s + (r.total_questions || 0), 0)
)

const renderedRoadmap = computed(() => {
  if (!roadmapContent.value) return ''
  return marked(roadmapContent.value, { breaks: true })
})

const renderedCard = computed(() => {
  if (!cardContent.value) return ''
  return marked(cardContent.value, { breaks: true })
})

function toggleExpand(id) {
  expandedId.value = expandedId.value === id ? null : id
}

async function selectRoadmap(rm) {
  activeRoadmapId.value = rm.id
  activeNodeKey.value = null
  rightMode.value = 'roadmap'
  rightTitle.value = rm.name
  roadmapContent.value = '加载中…'

  // 预加载题目缓存
  if (!questionsCache[rm.id]) {
    try {
      const resp = await fetch(`/api/roadmap/${rm.id}/questions`)
      if (resp.ok) questionsCache[rm.id] = await resp.json()
    } catch (e) { /* ignore */ }
  }

  try {
    const resp = await fetch(`/api/roadmap/${rm.id}/content`)
    if (resp.ok) {
      const data = await resp.json()
      roadmapContent.value = data.content || '（暂无内容）'
    }
  } catch (e) {
    roadmapContent.value = '（加载失败）'
  }
}

async function selectNode(rm, node) {
  const key = rm.id + '||' + node.name
  activeRoadmapId.value = rm.id
  activeNodeKey.value = key
  rightMode.value = 'node'
  rightTitle.value = `${node.name} ${node.timeline ? '(' + node.timeline + ')' : ''}`
  nodeQuestions.value = []
  expandedQid.value = null

  await loadNodeQuestions(rm.id, node.name)
}

  // v0.24: 时间线节点点击 → 加载知识点卡片 + 题目
async function selectTimelineNode(node) {
  const rmId = node._roadmapId
  activeRoadmapId.value = rmId
  activeNodeKey.value = rmId + '||' + node.name
  rightMode.value = 'card'
  rightTitle.value = `📖 ${node.name}`
  cardContent.value = ''
  nodeQuestions.value = []
  expandedQid.value = null

  // URL 安全编码（/ 双重编码防止 FastAPI 路径分割）
  const encodedName = encodeURIComponent(node.name).replace(/%2F/g, '%252F')

  // 加载知识点卡片
  try {
    const resp = await fetch(`/api/roadmap/${rmId}/card/${encodedName}`)
    if (resp.ok) {
      const data = await resp.json()
      cardContent.value = data.content || ''
    } else {
      cardContent.value = '__暂无知识点卡片__'
    }
  } catch (e) {
    cardContent.value = '__暂无知识点卡片__'
  }
  // 加载关联题目
  await loadNodeQuestions(rmId, node.name)
}

async function loadNodeQuestions(rmId, nodeName) {
  if (!questionsCache[rmId]) {
    try {
      const resp = await fetch(`/api/roadmap/${rmId}/questions`)
      if (resp.ok) questionsCache[rmId] = await resp.json()
    } catch (e) { return }
  }
  const nodes = questionsCache[rmId] || []
  const found = nodes.find(n => n.name === nodeName)
  nodeQuestions.value = found ? found.questions : []
}

function toggleAnswer(qid) {
  expandedQid.value = expandedQid.value === qid ? null : qid
}

function closeRight() {
  rightMode.value = 'empty'
  activeRoadmapId.value = null
  activeNodeKey.value = null
  roadmapContent.value = ''
  cardContent.value = ''
  nodeQuestions.value = []
  expandedQid.value = null
}

// 题目序号（1-indexed）
function qIndex(q) {
  return nodeQuestions.value.indexOf(q) + 1
}
</script>

<style scoped>
.roadmap-layout {
  display: flex;
  gap: 16px;
  height: 100%;
  min-height: 500px;
}

.rm-left {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow-y: auto;
  transition: flex 0.2s;
}

.rm-right {
  flex: 1;
  min-width: 0;
  background: rgba(10,14,28,0.3);
  border: 1px solid rgba(255,255,255,0.04);
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.rm-right-empty {
  justify-content: center;
  align-items: center;
}

.divider {
  width: 4px;
  cursor: col-resize;
  background: rgba(255,255,255,0.04);
  border-radius: 2px;
  flex-shrink: 0;
  transition: background 0.15s;
}
.divider:hover { background: rgba(79,136,255,0.3); }
.empty-hint {
  color: #5a6068;
  font-size: 13px;
  text-align: center;
  line-height: 1.8;
}

.card-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid rgba(255,255,255,0.06);
  flex-shrink: 0;
}
.card-title { font-size: 14px; font-weight: 700; color: #e8eaed; }
.card-close {
  background: transparent;
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 4px;
  color: #5a6068;
  cursor: pointer;
  font-size: 14px;
  padding: 2px 8px;
}
.card-close:hover { color: #e8eaed; border-color: rgba(255,255,255,0.2); }

/* 模式 A：文档渲染 */
.card-body {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  font-size: 13px;
  line-height: 1.7;
  color: #e8eaed;
}
.card-body :deep(h1) { font-size: 18px; font-weight: 800; color: #ffd700; margin: 16px 0 8px; }
.card-body :deep(h2) { font-size: 15px; font-weight: 700; color: #e8eaed; margin: 14px 0 6px; }
.card-body :deep(h3) { font-size: 13px; font-weight: 700; color: #6b9aff; margin: 12px 0 4px; }
.card-body :deep(strong) { color: #ffd700; }
.card-body :deep(code) { background: rgba(255,255,255,0.04); padding: 1px 5px; border-radius: 3px; font-size: 12px; }
.card-body :deep(pre) { background: rgba(0,0,0,0.3); padding: 12px; border-radius: 6px; overflow-x: auto; }
.card-body :deep(table) { width: 100%; border-collapse: collapse; margin: 8px 0; font-size: 12px; }
.card-body :deep(th) { background: rgba(79,136,255,0.1); padding: 6px 8px; text-align: left; font-weight: 600; color: #9aa0a8; border: 1px solid rgba(255,255,255,0.06); }
.card-body :deep(td) { padding: 6px 8px; border: 1px solid rgba(255,255,255,0.04); }
.card-body :deep(ul) { padding-left: 18px; margin: 4px 0; }
.card-body :deep(li) { margin: 2px 0; }
.card-body :deep(hr) { border: none; border-top: 1px solid rgba(255,255,255,0.06); margin: 12px 0; }
.card-body :deep(blockquote) { border-left: 3px solid #6b9aff; padding-left: 12px; color: #9aa0a8; margin: 8px 0; }

/* 模式 B：题目列表 */
.node-questions {
  flex: 1;
  overflow-y: auto;
  padding: 12px 16px;
}
.q-item {
  padding: 10px 12px;
  border: 1px solid rgba(255,255,255,0.04);
  border-radius: 6px;
  margin-bottom: 6px;
  cursor: pointer;
  transition: background 0.1s;
}
.q-item:hover { background: rgba(79,136,255,0.04); }
.q-header {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}
.q-num { color: #6b9aff; font-size: 12px; font-weight: 700; min-width: 24px; }
.q-text { flex: 1; font-size: 13px; color: #e8eaed; line-height: 1.5; }
.q-toggle { color: #5a6068; font-size: 10px; margin-top: 3px; }
.q-answer {
  margin-top: 8px;
  padding: 10px 12px;
  background: rgba(0,0,0,0.2);
  border-radius: 6px;
  font-size: 13px;
  color: #9aa0a8;
  line-height: 1.6;
  white-space: pre-wrap;
}
.empty-note { color: #5a6068; font-size: 13px; text-align: center; padding: 40px 0; }

/* v0.24 时间线视图 */
.view-toggle {
  display: flex;
  gap: 4px;
  padding: 6px 14px 8px;
  border-top: 1px solid rgba(255,255,255,0.04);
}
.view-toggle button {
  background: transparent;
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 4px;
  color: #5a6068;
  cursor: pointer;
  font-size: 11px;
  padding: 3px 10px;
  transition: all 0.15s;
}
.view-toggle button:hover { color: #9aa0a8; border-color: rgba(255,255,255,0.12); }
.view-toggle button.active { color: #6b9aff; border-color: rgba(107,154,255,0.3); background: rgba(107,154,255,0.06); }

.timeline-canvas {
  overflow-x: auto;
  overflow-y: auto;
  max-height: 500px;
  border-top: 1px solid rgba(255,255,255,0.04);
  padding-bottom: 8px;
}
.tl-node-group { cursor: pointer; }
.tl-node-rect { fill: rgba(107,154,255,0.08); stroke: rgba(107,154,255,0.2); transition: fill 0.15s; }
.tl-node-group:hover .tl-node-rect { fill: rgba(107,154,255,0.18); }
.tl-node-group.active .tl-node-rect { fill: rgba(107,154,255,0.25); stroke: #6b9aff; stroke-width: 1.5; }
.tl-node-text { pointer-events: none; }

/* v0.24 卡片模式 */
.card-body-wrap {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.card-body-wrap .card-body {
  flex: 0 0 45%;
  overflow-y: auto;
  padding-bottom: 8px;
}
.card-body-wrap .node-questions {
  flex: 1 1 0;
  overflow-y: auto;
  min-height: 0;
  padding-top: 8px;
}
.card-divider {
  padding: 10px 16px 4px;
  font-size: 12px;
  font-weight: 700;
  color: #6b9aff;
  border-top: 1px solid rgba(255,255,255,0.06);
  flex-shrink: 0;
}

.rm-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  flex-shrink: 0;
}
.rm-title { font-size: 15px; font-weight: 800; color: #e8eaed; }
.rm-subtitle { font-size: 12px; color: #9aa0a8; }

.roadmap-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
  overflow-y: auto;
}

.roadmap-card {
  background: rgba(15,20,35,0.6);
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 8px;
}
.roadmap-card.expanded { border-color: rgba(79,136,255,0.25); }
.roadmap-card.active { border-color: rgba(79,136,255,0.4); background: rgba(79,136,255,0.04); }

.card-header {
  display: flex;
  align-items: center;
  padding: 10px 14px;
  gap: 10px;
  cursor: pointer;
}
.card-header:hover { background: rgba(255,255,255,0.02); }
.card-name { flex: 1; font-size: 13px; font-weight: 700; color: #e8eaed; }
.card-count { font-size: 11px; color: #6b9aff; font-weight: 600; }
.expand-icon { font-size: 10px; color: #5a6068; cursor: pointer; padding: 4px; }

.node-list { border-top: 1px solid rgba(255,255,255,0.04); }
.node-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px 8px 24px;
  cursor: pointer;
  font-size: 12px;
  transition: background 0.1s;
}
.node-item:hover { background: rgba(79,136,255,0.04); }
.node-item.active { background: rgba(79,136,255,0.1); }
.node-time { color: #5a6068; font-size: 11px; min-width: 70px; }
.node-name { flex: 1; color: #e8eaed; }
.node-count { color: #9aa0a8; font-size: 11px; }

@media (max-width: 800px) {
  .roadmap-layout { flex-direction: column; }
  .rm-right { min-height: 300px; }
}
</style>
