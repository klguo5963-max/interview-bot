# 前端设计（v0.24 版）

> 本文档反映 `frontend/` 的设计状态。最后更新：v0.24

## 技术栈

- Vue 3 (Composition API + `<script setup>`)
- Vite 6 构建工具
- 纯 JS（无 TypeScript）
- 无 Vue Router / Pinia（单页够用，App.vue 面板切换）

## 组件架构

```
App.vue  (phase: idle | question | done, currentPanel: interview | questionBank | knowledgeMap | weakness | history)
├── Sidebar（App.vue 内联）
│   ├── 🎯 面试
│   ├── 📚 题库
│   ├── 🧠 知识图谱
│   ├── 📊 弱点分析
│   └── 📋 历史记录
├── ConfigPanel.vue          (props: loading, emits: start) — 模式选择 + 类目选择
├── ChatArea.vue             (props: messages)
├── InputBox.vue             (props: disabled, emits: submit) — 含停止按钮 + 查看答案按钮
├── ReportPanel.vue          (props: report)
├── HistoryList.vue          (历史记录列表，分模式展示)
├── HistoryDetail.vue        (单次面试详情)
├── QuestionBank.vue         (题库预览 + 搜索)
├── KnowledgeMap.vue         (知识图谱：15类目卡片 + 覆盖度进度)
├── RoadmapView.vue          (技术路线图：7条主线，时间线/列表双视图 + 文档 + 关联题目)
├── CategoryDetail.vue       (单类目详情)
├── RadarChart.vue           (六维雷达图)
├── WeaknessPanel.vue        (弱点分析)
└── composables/useInterview.js  (SSE 连接 + 事件路由 + 停止 + 断点续面 + 参考答案)
```

## 设计风格

- 暗色主题（Linear/Vercel 风格）
- 背景：`#080b16`
- 侧边栏：比主背景略深 `#0a0e1c`
- 卡片背景：`rgba(10,14,28,0.45)` 半透明毛玻璃
- 主要文字：`#e8eaed`
- 次要文字：`#9aa0a8`
- 强调色：面试官蓝 `#4f88ff` / 评价绿 `#43a047` / 警告橙 `#ff8f00`

## 页面布局（v0.4 双栏 + 面板切换）

```
┌──────────────────────────────────────────────────────────┐
│  🎯 AI 面试助手                       [待开始]           │
├────────────┬─────────────────────────────────────────────┤
│  侧边栏     │  主内容区                                    │
│  width:260  │  flex:1                                      │
│  bg:#0a0e1c │                                             │
│            │  根据 currentPanel 显示不同面板：               │
│  🎯 面试    │  ┌─ interview ───────────────────────────┐  │
│  📚 题库    │  │  ConfigPanel（idle）                   │  │
│  🧠 知识图谱 │  │  ChatArea + InputBox（question）       │  │
│  📊 弱点分析 │  │  ReportPanel（done）                   │  │
│  📋 历史    │  └────────────────────────────────────────┘  │
│            │                                             │
│            │  或                                          │
│            │  ┌─ questionBank ──────────────────────────┐  │
│            │  │  题库列表                                │  │
│            │  └──────────────────────────────────────────┘  │
│            │                                             │
│            │  或                                          │
│            │  ┌─ knowledgeMap ──────────────────────────┐  │
│            │  │  15类目卡片网格 + 覆盖度进度条             │  │
│            │  │  点击类目 → 路线图双栏（左列表/时间线 + 右文档/题目）│  │
│            │  └──────────────────────────────────────────┘  │
│            │                                             │
│            │  或                                          │
│            │  ┌─ weakness ──────────────────────────────┐  │
│            │  │  弱点分析列表 + 雷达图                    │  │
│            │  └──────────────────────────────────────────┘  │
│            │                                             │
│            │  或                                          │
│            │  ┌─ history ───────────────────────────────┐  │
│            │  │  历史面试列表 → 详情展开                  │  │
│            │  └──────────────────────────────────────────┘  │
└────────────┴─────────────────────────────────────────────┘
```

**响应式：** 浏览器宽度 < 800px 时侧边栏隐藏。

## 页面状态机

### App.vue 的 phase

| phase | 含义 | 显示内容 |
|-------|------|---------|
| idle | 未开始 | ConfigPanel |
| question | 面试中 | ChatArea + InputBox |
| done | 面试结束 | ChatArea + ReportPanel + 再来一次 |

### App.vue 的 currentPanel

| currentPanel | 含义 | 渲染组件 |
|-------------|------|---------|
| interview | 面试模式（含 ConfigPanel/ChatArea/ReportPanel） | 根据 phase 切换 |
| questionBank | 题库查看 | QuestionBank.vue |
| knowledgeMap | 知识图谱 | KnowledgeMap.vue |
| weakness | 弱点分析 | WeaknessPanel.vue + RadarChart.vue |
| history | 历史记录 | HistoryList.vue → HistoryDetail.vue |

## 对话消息类型

| 类型 | 展示样式 |
|------|---------|
| status | 居中状态文字（蓝色） |
| intro | 面试官蓝色气泡（带"自我介绍"标签） |
| question | 面试官蓝色气泡（可能带 [基础]/[项目] 前缀和 P0/P1/P2 badge） |
| answer | 用户气泡（绿色） |
| follow_up | 面试官蓝色气泡（带"🔍 追问"标签） |
| evaluation | 评分卡片（⭐评分+亮点+改进） |
| reference_answer | 参考答案卡片（「查看答案」按钮切换显示） |
| report | 综合评价报告 |
| error | 居中错误文字（红色） |

## 组件接口表

| 组件 | Props | Emits | 说明 |
|------|-------|-------|------|
| ConfigPanel.vue | `loading: Boolean`, `categories: Array` | `start` | resume/JD 输入 + 文件上传 + 模式选择 + 类目选择（全维） |
| ChatArea.vue | `messages: Array` | — | 消息气泡列表，自动滚动到底 |
| InputBox.vue | `disabled: Boolean`, `referenceAnswer: String`, `showAnswer: Boolean` | `submit`, `stop`, `toggleAnswer` | 回答输入框 + 发送按钮 + 停止按钮 + 查看答案按钮 |
| ReportPanel.vue | `report: Object` | — | 综合评价报告展示 |
| KnowledgeMap.vue | — | `selectCategory` | 15 类目卡片网格 + 覆盖度进度，点击进入 RoadmapView |
| RoadmapView.vue | `category: String` | `back` | 7 条路线图，时间线/列表双视图 + 文档 + 关联题目 |
| CategoryDetail.vue | `category: String` | `back` | 单类目详情 |
| RadarChart.vue | — | — | 六维雷达图（Canvas 自绘，无外部依赖） |
| WeaknessPanel.vue | — | — | 弱点分析列表（内部 fetch /api/profile） |
| HistoryList.vue | — | `select(id)` | 历史记录列表（内部 fetch /api/history） |
| HistoryDetail.vue | `recordId: String` | `back` | 单次面试详情 |
| QuestionBank.vue | — | — | 题库列表（内部 fetch /api/questions） |

## SSE 连接管理（useInterview.js）

```javascript
// composables/useInterview.js
// 使用 fetch + ReadableStream 读取 SSE 流

async function startInterview(resume, jd, numQuestions, mode) {
  const response = await fetch('/api/interview/start', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({resume, jd, num_questions: numQuestions, mode})
  })
  const reader = response.body.getReader()
  const decoder = new TextDecoder()

  while (true) {
    const {done, value} = await reader.read()
    if (done) break
    const text = decoder.decode(value)
    for (const line of text.split('\n')) {
      if (line.startsWith('data: ')) {
        const event = JSON.parse(line.slice(6))
        handleEvent(event) // 分发到各消息类型
      }
    }
  }
}
```

## 版本变更记录

| 版本 | 变更 |
|------|------|
| v0.1 | 初始设计 |
| v0.2 | 实现 ConfigPanel/ChatArea/InputBox/ReportPanel + useInterview |
| v0.3 | ConfigPanel 增加文件上传按钮（PDF/DOCX） |
| v0.4 | 双栏 flex 布局，新增侧边栏 |
| v0.5 | 新增 HistoryList + HistoryDetail |
| v0.6 | 新增 QuestionBank |
| v0.7 | 新增 WeaknessPanel + RadarChart |
| v0.8 | 全维练习模式（mode 选择 + 配置面板调整） |
| v0.9 | 优先级 badge 渲染 |
| v0.10 | 自我介绍环节 + intro 消息类型 |
| v0.11 | 全维模式无综合评价报告 |
| v0.12 | KnowledgeMap 进度条 + ✅ 标签 + 答案显示 |
| v0.13 | KnowledgeMap depth 分组折叠（L1-L4） |
| v0.14 | 追问重构：每道题最多追问 2-3 轮 |
| v0.15 | 历史记录分模式展示（JD/full 分栏） |
| v0.16 | 断点续面：面试中断后可恢复 |
| v0.17 | 知识图谱改为 15 类目卡片视图 + 题库搜索 |
| v0.18 | ConfigPanel 全维模式类目选择 + 不限题数 + 停止按钮 |
| v0.19 | 全维练习全覆盖提示 + 进度显示（已出/总题数） |
| v0.20 | 技术路线图：7 条主线集成到知识图谱面板 |
| v0.21 | RoadmapView：右侧完整文档展示 + 节点关联题目 |
| v0.22 | 参考答案：出题后自动生成，InputBox 显示「查看答案」按钮 |
| v0.23 | RoadmapView：时间线 SVG 可视化 + 演进箭头 + 知识点卡片 |
| v0.24 | 题库去重 + 类目缺口补题 |
