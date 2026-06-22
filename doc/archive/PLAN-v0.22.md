# 项目规划 — AI 面试助手 v0.22
> 版本：v0.22（技术路线图右侧展示完整文档 + 关联题目与答案）
> 状态：📋 规划完成，待用户确认

---

## 第一面

- **用户**：通过技术路线图系统学习的面试备考者
- **场景**：点击主线看演进脉络文档，点击技术节点看该节点下的题目和答案
- **输入**：7 条主线 markdown 文档 + 245 道题关联映射 + 题库数据
- **输出**：
  - 左：路线图列表（主线+节点）
  - 右：主线文档 / 节点题目+答案（根据点击位置切换）
- **约束**：
  - 不改 roadmap markdown 文档
  - 不改 question_tags.json 映射
  - 不改 SSE / 面试流程 / 存档

---

## 可行性评估

| 改动 | 涉及文件 | 风险 |
|------|---------|------|
| 后端：节点题目API增加answer字段 | `api/app.py` | 🟢 字段追加 |
| 前端：右侧面板改为文档/题目双模式 | `RoadmapView.vue` | 🟡 中等改动 |
| 前端：题目列表展示答案（可展开） | `RoadmapView.vue` | 🟢 模板新增 |

全部 🟢-🟡，可合为一个版本。

---

## 任务清单

### 通路层

#### 任务 1：后端 `/api/roadmap/{id}/questions` 增加 answer 字段

**当前代码状态：**
```python
questions.append({
    "id": qid,
    "question": q.get("question", "")[:80],
    "topic": q.get("topic", ""),
})
```

**改动方案：**
改为返回完整题目和答案（题目文本不截断、增加 answer 字段）：
```python
questions.append({
    "id": qid,
    "question": q.get("question", ""),
    "answer": q.get("answer", "")[:300],
    "topic": q.get("topic", ""),
})
```

同时按节点独立返回，便于前端只展示选中节点的题。

**完成标准：** `/api/roadmap/{id}/questions` 返回的每个题目包含 answer 字段

#### 任务 2：RoadmapView 右侧面板双模式

**当前状态：**
- 点击主线 → 在卡片弹出区域（右侧）展示知识卡片
- 点击节点 → 也在右侧展示知识卡片
- 主线的题目列表在节点详情中，而不是右侧面板

**改动方案：**
右侧面板两种显示模式：

**模式 A — 主线文档：**
```
点击主线标题 → 右侧显示完整 markdown 文档（含目录、时间线、所有节点）
```

**模式 B — 节点题目：**
```
点击节点 → 右侧显示该技术节点下的所有关联题目
每道题显示：序号. 题目文本
点击题目可展开查看答案
```

**状态管理：**
```javascript
const rightPanel = ref({ mode: 'empty' })  // {mode:'empty'} | {mode:'roadmap', content: markdown, title: ...} | {mode:'node', questions: [...], title: ...}
```

**完成标准：** 右侧面板根据点击内容切换显示模式和题目/文档，不会出现知识卡片

#### 任务 3：题目展开查看答案

**当前状态：**
题目列表只显示题目文本，没有答案。

**改动方案：**
每道题显示为可点击的条目，点击展开/收起答案：
```html
<div v-for="q in questions" :key="q.id" class="q-item" @click="toggleAnswer(q.id)">
  <div class="q-text">{{ q.question }}</div>
  <div v-if="q.id === expandedAnswerId" class="q-answer">{{ q.answer }}</div>
</div>
```

**完成标准：** 点击题目展开答案，再次点击收起

---

## 层间依赖

- 任务 1（API 加 answer）← 无依赖
- 任务 2（双模式） ← 无依赖（前端逻辑调整）
- 任务 3（展开答案） ← 依赖任务 1（需要 answer 数据）

## 验证清单

### 后端验证
| # | 命令 | 预期 |
|---|------|------|
| 1 | `curl -s /api/roadmap/01-text-representation/questions` | 每道题含 answer 字段 |

### 前端验证
| # | 操作 | 预期 |
|---|------|------|
| 1 | 点击主线标题 | 右侧显示完整 markdown 文档 |
| 2 | 点击技术节点 | 右侧切换到题目列表 |
| 3 | 点击题目 | 展开显示答案 |
| 4 | 再次点击题目 | 收起答案 |
| 5 | 点击另一条主线 | 右侧切换为文档 |
| 6 | 关闭右侧面板的 ✕ | 右侧消失，左侧占满 |

### 回归验证
```bash
cd /mnt/d/myproject/99-interview-bot/frontend && npm run build
curl -s http://localhost:8000/api/health
```
预期：构建通过，服务健康
