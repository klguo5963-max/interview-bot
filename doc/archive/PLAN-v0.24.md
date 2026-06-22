# 项目规划 — AI 面试助手 v0.24
> 版本：v0.24（知识图谱前端增强 — 时间线可视化 + 演进箭头 + 知识点卡片）
> 状态：📋 规划完成，待用户确认

---

## 第一面

- **用户**：面试备考者，已刷过题、看过路线图文档，现在想直观看到技术的演进脉络
- **场景**：打开技术路线图，看到一条时间线，上面节点按年份排列，节点之间有箭头表示谁从谁演进而来。点一个节点，右边显示这个知识点的卡片（问题→方案→对比→演进→面试要点）和关联题目
- **输入**：已有数据 —
  - `data/question_tags.json`（7条主线 × ~200节点，每个节点有 timeline/evolves_to/evolves_from/qids）
  - `GET /api/roadmap`（返回完整路线图 JSON，含 node 的 timeline/evolves_to/evolves_from）
  - `GET /api/roadmap/{id}/questions`（节点→题目映射）
  - `GET /api/roadmap/{id}/card/{node_name}`（知识点卡片 markdown）
- **输出**：RoadmapView 左面板增加「时间线视图」模式 — SVG 时间线图谱，节点按年份定位，演进连线带箭头，点击节点显示卡片+题目
- **约束**：
  - 不改后端 API（5 个端点已完整）
  - 不新增前端 npm 依赖（纯 SVG + Vue 渲染）
  - 不改 KnowledgeMap.vue 和 CategoryDetail.vue（与本次无关）
  - RoadmapView 现有列表视图保留，新增时间线模式作为切换，不删旧代码
  - 知识点卡片大部分尚未编写（30 个 NODE_CARD_MAP 只有 5 个 md 文件）— 卡片不存在时优雅降级，不报错

---

## 可行性评估

| 改动 | 涉及文件 | 风险 |
|------|---------|------|
| RoadmapView 新增时间线 SVG 渲染 | `RoadmapView.vue` | 🟡 核心改动，需正确计算节点坐标和箭头路径 |
| 视图切换按钮（列表 ↔ 时间线） | `RoadmapView.vue` template | 🟢 简单 toggle |
| 点击节点 → 加载知识点卡片 | `RoadmapView.vue` script | 🟢 已有 API，复用 selectNode 逻辑 |
| CSS 时间线/箭头样式 | `RoadmapView.vue` style | 🟢 纯样式 |

> 🟡 风险在于 SVG 布局计算 — 节点需要按年份分列排布，箭头跨列连接。需要处理好节点密集区的防重叠。

---

## 通路层（前后端数据通路）

### 任务 1：时间线视图基本布局（SVG 容器 + 年份轴 + 节点定位）

**文件：** `frontend/src/components/RoadmapView.vue`

**改动方案：**

在现有 `node-list`（文本列表）之后，新增 SVG 时间线容器：

```html
<!-- 新增：时间线视图切换按钮 -->
<div class="view-toggle" v-if="expandedId">
  <button :class="{ active: viewMode === 'list' }" @click="viewMode = 'list'">📋 列表</button>
  <button :class="{ active: viewMode === 'timeline' }" @click="viewMode = 'timeline'">📊 时间线</button>
</div>

<!-- 新增：SVG 时间线视图 -->
<div v-if="expandedId && viewMode === 'timeline'" class="timeline-canvas">
  <svg :width="timelineWidth" :height="timelineHeight">
    <!-- 年份轴线 -->
    <line x1="40" y1="30" :x2="timelineWidth - 20" y2="30" stroke="rgba(255,255,255,0.1)" />
    <!-- 年份标签 + 刻度 -->
    <text v-for="year in yearRange" :x="yearX(year)" y="22" ...>{{ year }}</text>
    <line v-for="year in yearRange" :x1="yearX(year)" y1="28" :x2="yearX(year)" y2="35" ... />

    <!-- 演进箭头 -->
    <path v-for="edge in timelineEdges" :d="edge.path" ... />

    <!-- 节点 -->
    <g v-for="node in timelineNodes" @click="selectTimelineNode(node)" ...>
      <rect :x="node.x" :y="node.y" rx="6" ... />
      <text :x="node.x + 8" :y="node.y + 18" ...>{{ node.name }}</text>
    </g>
  </svg>
</div>
```

**数据处理（新增 computed/function）：**

```javascript
const viewMode = ref('list')  // 'list' | 'timeline'

const timelineData = computed(() => {
  // 从当前展开的 roadmap 获取节点列表，解析 timeline 年份
  const rm = roadmaps.value.find(r => r.id === expandedId.value)
  if (!rm || !rm.nodes) return { years: [], nodes: [], edges: [] }

  // 收集所有年份
  const nodes = rm.nodes.map(n => ({
    ...n,
    year: parseInt(n.timeline) || 0
  })).filter(n => n.year > 0).sort((a, b) => a.year - b.year)

  const years = [...new Set(nodes.map(n => n.year))].sort()
  // 每列宽度 = 总宽 / 年数，最少 120px/列 保证标签可读
  // 总宽 = max(年数 * 120, 容器宽度)

  // 节点坐标：x = yearColumn, y = 逐行排列（同列节点竖排）
  // 箭头：edges = nodes.filter(n => n.evolves_from) → path from source to target

  return { years, nodes, edges }
})
```

**节点定位算法：**
```
每列 X = 左边距 + (列索引 * 列宽)
列内节点 Y = 轴线下方 + (节点索引 * 节点间隔)  // 50px 间隔
编码宽度 ~60px, 高度 24px（截断 + hover tooltip 显示全名）
箭头从 source 节点右侧中心 → target 节点左侧中心
```

**约束：**
- 不改现有的 `node-list` div（保留为 `viewMode === 'list'` 的普通列表）
- 不改 `selectRoadmap`、`selectNode` 等核心方法
- 不改 `rightMode` 三类状态逻辑

**完成标准：**
- 展开一条主线后，可切换到时间线视图
- SVG 画布显示年份轴（从最早年份到最晚年份）
- 节点按年份分列排列，同列节点竖排
- 节点名称超长时截断显示，hover 显示完整名称

---

### 任务 2：演进箭头连线

**文件：** `frontend/src/components/RoadmapView.vue`

**改动方案：**

解析 `question_tags.json` 中每个节点的 `evolves_from` 字段，生成连线数据：

```javascript
const timelineEdges = computed(() => {
  const edges = []
  const nodes = timelineData.value.nodes
  for (const node of nodes) {
    if (!node.evolves_from) continue
    // 查找 source 节点（可能跨不同年份列）
    const source = nodes.find(n => n.name === node.evolves_from)
    if (!source) continue

    // 计算箭头路径：source 节点右侧 → target 节点左侧
    // 如果同列（同年）：垂直箭头向下
    // 如果跨列：贝塞尔曲线 path
    const fromX = source.x + NODE_WIDTH
    const fromY = source.y + NODE_HEIGHT / 2
    const toX = node.x
    const toY = node.y + NODE_HEIGHT / 2

    if (source.year === node.year) {
      // 同列：直线下箭头
      edges.push({
        path: `M${fromX} ${fromY} L${fromX} ${toY} L${toX} ${toY}`,
        source: source.name,
        target: node.name
      })
    } else {
      // 跨列：贝塞尔曲线
      const cx = (fromX + toX) / 2
      edges.push({
        path: `M${fromX} ${fromY} C${cx} ${fromY} ${cx} ${toY} ${toX - 5} ${toY} L${toX} ${toY} l-5 3 l5 -3 l-5 -3`,
        source: source.name,
        target: node.name
      })
    }
  }
  return edges
})
```

**箭头样式：**
```css
.edge-line {
  fill: none;
  stroke: rgba(107, 154, 255, 0.3);
  stroke-width: 1.5;
  marker-end: url(#arrowhead);
}
```

**约束：**
- 只连 `evolves_from` 有值的节点
- `evolves_from` 字段只在部分节点有（目前仅 01-text-representation 和 02-sequence-modeling 主线有）— 无则跳过
- 跨列箭头不遮挡节点标签

**完成标准：**
- 展开「文本表示演进」主线时，Word2Vec → ELMo → BERT 之间有箭头
- 箭头颜色与节点区分（半透明蓝色）
- 无 evolves_from 的节点不显示连线

---

### 任务 3：点击节点加载知识点卡片

**文件：** `frontend/src/components/RoadmapView.vue`

**改动方案：**

新增 `rightMode = 'card'`，点击时间线节点时调用 `GET /api/roadmap/{id}/card/{name}` 加载卡片：

```javascript
async function selectTimelineNode(node) {
  activeRoadmapId.value = node._roadmapId
  activeNodeKey.value = node._roadmapId + '||' + node.name
  rightMode.value = 'card'
  rightTitle.value = `📖 ${node.name}`
  cardContent.value = '加载中…'

  // 加载知识点卡片
  try {
    const resp = await fetch(`/api/roadmap/${node._roadmapId}/card/${encodeURIComponent(node.name)}`)
    if (resp.ok) {
      const data = await resp.json()
      cardContent.value = data.content ? marked(data.content) : ''
    }
  } catch (e) {
    cardContent.value = '<p class="card-unavailable">暂无知识点卡片</p>'
  }

  // 同时加载题目（复用现有 selectNode 的题目逻辑）
  // 不重复调 selectNode，避免覆盖 rightMode
  // 在卡片下方展示关联题目
  loadNodeQuestions(node._roadmapId, node.name)
}
```

**右侧面板变更：** 新增 `rightMode === 'card'` 分支，卡片内容上方展示 rendered 卡片 markdown，下方展示关联题目列表（复用 node-questions 逻辑）。

**约束：**
- 卡片不存在时（API 返回 404）降级显示「暂无知识点卡片」，不报错
- 与现有 `rightMode = 'node'`（纯题目模式）共存，不互相覆盖

**完成标准：**
- 点击时间线上的「Adapter」节点 → 右侧显示 adapter.md 的知识点卡片内容
- 点击「Word2Vec」节点（无对应卡片文件）→ 右侧显示降级提示 + 关联题目
- 卡片渲染使用 marked（已有依赖）

---

## 边界层（边界与稳定）

### 任务 4：边界处理

**文件：** `frontend/src/components/RoadmapView.vue`

| 边界场景 | 处理 |
|---------|------|
| 节点 timeline 为空/非数字 | 过滤掉，不显示在时间轴上 |
| 同一年份节点过多（>10） | 限制列内最多显示 10 个，超出显示 "+N 个" 折叠 |
| evolves_from 指向不存在的节点 | `nodes.find()` 返回 undefined → 跳过该连线 |
| 卡片 API 返回 404 | catch → 显示「暂无知识点卡片」 |
| 时间线 SVG 宽度超出容器 | SVG 设置 `overflow-x: auto`，可水平滚动 |
| 数据未加载完（roadmaps 为空） | `v-if="roadmaps.length > 0"` 保护 |
| 切换主线时 viewMode 状态 | `toggleExpand()` 时不重置 viewMode，保留用户偏好 |
| 切换回列表视图 | `viewMode = 'list'` 时隐藏 SVG，显示原 node-list |

**完成标准：**
- 空 timeline 节点不出现在时间轴
- 同列 10+ 节点的列折叠显示
- 404 卡片不崩溃，显示降级提示
- 切换主线不丢失视图模式

---

## 体验层（用户体验细节）

### 任务 5：交互与视觉优化

| 操作 | 行为 |
|------|------|
| 展开一条主线 | 默认显示列表视图（保留现有体验） |
| 点击「📊 时间线」按钮 | 左面板切换为 SVG 时间线 |
| 点击「📋 列表」按钮 | 切换回文本节点列表 |
| hover 时间线节点 | 节点高亮 + tooltip 显示完整名称 + 年份 + 题数 |
| 点击时间线节点 | 节点高亮选中态，右侧显示知识点卡片 + 关联题目 |
| 重难点节点 | 用特殊颜色标记（如 timeline 为重点节点） |
| 节点超长名称 | 截断 8 字，hover tooltip 显示全名 |

**时间线视觉样式：**
```css
.timeline-node { fill: rgba(107, 154, 255, 0.15); stroke: rgba(107, 154, 255, 0.4); }
.timeline-node:hover { fill: rgba(107, 154, 255, 0.25); }
.timeline-node.active { fill: rgba(107, 154, 255, 0.35); stroke: #6b9aff; }
.timeline-node-text { fill: #e8eaed; font-size: 11px; }
.year-label { fill: #5a6068; font-size: 11px; }
```

---

## 层间依赖

- 任务 1（SVG 布局）← 无依赖
- 任务 2（演进箭头）← 依赖任务 1（节点坐标需要先算出）
- 任务 3（知识点卡片）← 依赖任务 1（节点需要可点击）
- 任务 4（边界处理）← 依赖任务 1/2/3（在所有基础功能完成后做边界加固）
- 任务 5（交互优化）← 依赖任务 1/2/3

---

## 验证清单

### 功能验证

| # | 操作 | 预期 |
|---|------|------|
| 1 | 打开路线图 → 展开「文本表示演进」 | 下方显示节点列表（默认视图） |
| 2 | 点击「📊 时间线」按钮 | 左面板切换为 SVG 时间线，年份轴可见，节点按年份分列 |
| 3 | 查看 2013 列 | Word2Vec、GloVe、FastText 等排列在该列 |
| 4 | 点击 Word2Vec 节点 | 右侧面板显示知识点卡片降级提示 + 关联题目列表 |
| 5 | 点击「📋 列表」 | 切换回文本节点列表 |
| 6 | 查看箭头 | Word2Vec → ELMo → BERT 三条之间有蓝色箭头连线 |
| 7 | 展开「序列建模演进」 | 切换到该主线，时间线重新渲染 |
| 8 | 展开「微调范式演进」 | 节点 timeline 字段不存在 → 不对齐，但其他节点正常显示 |
| 9 | 点击 Adapter 节点 | 右侧显示 adapter.md 的完整卡片内容 |
| 10 | 浏览器窗口缩小到 900px | SVG 可水平滚动，不溢出 |

### 回归验证

| # | 操作 | 预期 |
|---|------|------|
| 1 | RoadmapView 列表视图下展开主线 | 与改动前行为完全一致 |
| 2 | RoadmapView 列表视图下点击节点 | 右侧显示题目列表，与改动前一致 |
| 3 | RoadmapView 可拖拽分割线 | 正常工作 |
| 4 | 右侧关闭按钮「✕」 | 正常工作 |
| 5 | KnowledgeMap 类目卡片点击 | 正常跳转 CategoryDetail |
| 6 | App.vue 侧边栏按钮切换 | 知识图谱 ↔ 技术路线图正常切换 |
| 7 | `cd frontend && npm run build` | 构建通过，无 JS 错误 |

---

## 数据流图

```
用户点击「技术路线图」
  │
  ▼
GET /api/roadmap → 7条主线（nodes: [{name, timeline, evolves_to, evolves_from, question_count}, ...]）
  │
  ├── 列表视图（默认）              ── 保持不变 ──
  │
  └── 时间线视图（新增）
        │
        ├─ 解析节点 timeline → 年份列
        ├─ 解析 evolves_from   → 连线 edges
        ├─ 渲染 SVG：
        │   ├─ <line> 年份轴
        │   ├─ <text> 年份标签
        │   ├─ <rect> 节点卡片
        │   ├─ <path> 演进箭头
        │   └─ <text> 节点名称
        │
        └─ 点击节点 → GET /api/roadmap/{id}/card/{name}
                         ├─ 有卡片 → marked 渲染显示
                         └─ 404     → 降级提示
                      → GET /api/roadmap/{id}/questions (缓存)
                         └─ 关联题目列表
```

---

## 不改的清单

- 后端 API（5 个端点完全不动）
- KnowledgeMap.vue（类目卡片网格）
- CategoryDetail.vue（类目详情+L1-L4 路线图）
- App.vue 侧边栏路由逻辑
- 双栏拖拽逻辑
- 现有 `rightMode` 三种状态（empty/roadmap/node）— 只新增一个 'card' 状态
- npm 依赖（不新增任何包）
- `data/question_tags.json`、`data/roadmaps/*.json`、`doc/roadmap/*.md`
