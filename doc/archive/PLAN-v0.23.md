# 项目规划 — AI 面试助手 v0.23
> 版本：v0.23（查看答案功能 — 出题后自动生成参考答案，用户可选择查看并用其作答）
> 状态：✅ 已完成

---

## 第一面

- **用户**：面试备考者，看到题目后想先看参考答案，看完后直接用参考答案作答或自己写回答
- **场景**：每次出题后，后端自动调用 LLM 生成参考答案并推送给前端。前端按钮行增加「查看答案」按钮，点击展开参考答案，按钮变为「用此答案作答」。用户两个选择：
  1. 点「用此答案作答」→ 以参考答案作为回答提交 → 触发评价 → 下一题
  2. 自己在输入框写回答 → 点「发送」→ 用自己的回答提交 → 触发评价 → 下一题
- **输入**：当前题目文本 + `interview-answer` 回答框架 SKILL.md（已加载）→ LLM 生成参考答案
- **输出**：前端显示参考答案（仅在用户点击按钮后展开），参考答案存入历史记录
- **约束**：
  - 不改变现有面试流程（发送、停止功能完全不受影响）
  - 不改变 SSE 事件类型（仅新增一个 `reference_answer` 事件）
  - 全维练习和岗位模拟两种模式都要支持
  - 用户可以选择自己回答问题，也可以选择查看答案并用其作答
  - 参考答案必须持久化到面试存档中，历史记录可查看

---

## 可行性评估

| 改动 | 涉及文件 | 风险 |
|------|---------|------|
| 后端：新增 `generate_reference_answer()` 函数 | `tools/flow.py` | 🟢 纯新函数 |
| 后端：出题后立即调用 LLM 生成参考答案 | `tools/flow.py` Step 3 循环 | 🟡 增加一次 LLM 调用，影响出题到等待回答的延迟 |
| 后端：SSE 新增 `reference_answer` 事件 | `tools/flow.py` | 🟢 新增事件类型 |
| 前端：`useInterview.js` 新增 `referenceAnswer` 状态 | `useInterview.js` | 🟢 新增响应式变量 |
| 前端：`App.vue` btn-row 增加「查看答案/用此答案作答」按钮 | `App.vue` | 🟢 按钮新增 |
| 前端：用此答案作答 → 提交参考答案触发评价 | `App.vue` + `useInterview.js` | 🟢 submitAnswer 复用 |
| 前端：参考答案展示区域 + 收起功能 | `App.vue` | 🟢 v-show 控制 |
| 后端：参考答存入历史记录 | `schema/session.py` + `tools/flow.py` + `tools/archiver.py` | 🟢 字段追加 |

> 🟡 风险在于参考答案生成的 LLM 调用耗时。建议：在发送 question 事件后、awaiting_answer 之前并行生成，即使生成慢也不阻塞用户输入，用户可以先写自己的回答。

---

## 通路层（前后端数据通路）

### 任务 1：后端 `RoundRecord` schema 增加 `reference_answer` 字段

**文件：** `schema/session.py`

**改动：** `RoundRecord` 增加 `reference_answer` 可选字段：

```python
class RoundRecord(BaseModel):
    """单轮问答记录（含多轮追问）"""
    question: QuestionItem
    answer: str = ""
    reference_answer: str = ""  # 新增：本轮题目的参考答案
    follow_ups: list[str] = []
    drill_answers: list[str] = []
    evaluation: Optional[QuestionEvaluation] = None
```

### 任务 2：后端新增 `generate_reference_answer()` 函数

**文件：** `tools/flow.py`

**设计：** 新增独立函数，以 `interview-answer` SKILL.md 的核心原则为 system prompt，题目为用户 message，调用 LLM 生成参考答案。

```python
# tools/flow.py 中新增

REFERENCE_ANSWER_SYSTEM_PROMPT = """你是一位资深技术面试官，需要为以下面试题提供参考答案。

## 核心原则
面试回答是在聊天，不是在念 PPT。你写的参考答案要像一个真实候选人在说话，而不是念教科书。

### 自检六步
1. 一句话带出痛点（"其实核心就是XXX"）
2. 我做了什么（自然过渡）
3. 为什么选这个、放弃什么（"试过X，不好因为…"）
4. 一个关键数字 + 怎么测的
5. 边界条件一句话（留给追问，不讲完）
6. 留一个可追问的钩子

### 回答长度控制
- 简单问题（如"什么是RAG"、"为什么用BERT"）：20-30秒，3-4句话
- 复杂问题（如"怎么设计高并发"）：90-120秒，不超过6个要点

### 风格要求
- 口语化：用"我们"、"实际上"、"说白了"，不用"首先其次再次最后"
- 有观点有取舍：每个技术选择带判断，说为什么选这个不选那个
- 数字要具体：不要"显著提升"，要"命中率从15%涨到18%"
- 说边界条件和代价：每个方案的局限性主动提
- 不要出现"问题：""方案：""代价："等框架标签

### 回答结构
简单问题：一句话定调 → 1-2个要点（每点带决策+数据）→ 一句收尾
复杂问题：总纲一句话 → 分3-5个模块（每模块：做了什么10秒 + 为什么+数据10秒）→ 收尾

输出高质量的、像真人说出来的参考答案。"""

async def generate_reference_answer(question: str, llm: LLMClient) -> str:
    """根据面试题生成参考答案

    使用 interview-answer 回答框架，生成口语化、有数据、有取舍的参考答案。
    """
    if not question.strip():
        return ""

    from pydantic import BaseModel
    class RefAnswer(BaseModel):
        answer: str

    messages = [
        {"role": "system", "content": REFERENCE_ANSWER_SYSTEM_PROMPT},
        {"role": "user", "content": f"请为以下面试题提供参考答案：\n\n{question}"},
    ]

    try:
        result = await llm.call(messages=messages, response_format=RefAnswer)
        return result.answer.strip()
    except Exception as e:
        logger.warning(f"生成参考答案失败: {e}")
        return ""
```

### 任务 3：SSE 新增 `reference_answer` 事件 + 存入 session

**文件：** `tools/flow.py`

**修改 Step 3 循环**：在 `yield ev_question()` 之后、`yield ev_awaiting()` 之前，异步生成参考答案并 yield 新事件。

```python
# 在 flow.py Step 3 循环中（第 248 行附近）
# 发题
display_index = (asked_before if mode == "full" else 0) + qi + 1
yield ev_question(q_item.question, index=display_index, total=progress_total)

# 新增：生成参考答案（不阻塞用户，用独立任务）
ref_answer = await generate_reference_answer(q_item.question, llm)
if ref_answer:
    round_rec.reference_answer = ref_answer  # 存入 session round 记录
    yield {"type": "reference_answer", "text": ref_answer, "question_index": qi}

# 等待回答
yield ev_awaiting()
answer = await session.wait_for_answer()
```

**SSE 事件时序变化：**

```
原来：session_id → status → question → awaiting_answer → ...
现在：session_id → status → question → reference_answer → awaiting_answer → ...
```

**新增 SSE 事件定义：**

```json
{"type": "reference_answer", "text": "参考答案的文本内容...", "question_index": 0}
```

**事件类型更新（需要更新 doc/FLOW.md 和 doc/API.md）：**

| 事件 | 说明 |
|------|------|
| `reference_answer` | 当前题的参考答案（前端存储不展示，点击按钮后显示） |

### 任务 4：存档时持久化 reference_answer

**文件：** `tools/archiver.py` + `schema/session.py`

**设计：** `RoundRecord` 已有 `reference_answer` 字段，Pydantic 的 `model_dump()` 会自动包含它。`InterviewSession.to_dict()` 中的 `rounds` 序列化使用 `r.model_dump()`，所以参考答自然进入 JSON 存档。

**关键点：** 需要确保 `RoundRecord.reference_answer` 在 `to_dict()` 中被包含——Pydantic BaseModel 默认包含所有字段。

**验证方式：** 面试完成后，打开 `data/full/` 或 `data/jd/` 下的存档 JSON，检查每个 round 是否包含 `reference_answer` 字段。

### 任务 5：前端 `useInterview.js` 新增 `referenceAnswer` 状态

**文件：** `frontend/src/composables/useInterview.js`

**改动：**
1. 新增 `referenceAnswers` reactive map：`const referenceAnswers = reactive({})` 键为 question_index，值为答案文本
2. 在 `handleEvent()` 中新增 `reference_answer` 分支
3. 新增 `getReferenceAnswer(index)` 方法返回指定题号的答案
4. 导出新状态和方法

```javascript
// useInterview.js 新增
const referenceAnswers = reactive({})

function handleEvent(event) {
    switch (event.type) {
      // ... 现有分支不变
      case 'reference_answer':
        // 存储但不显示（前端控制显示/隐藏）
        if (event.question_index !== undefined) {
          referenceAnswers[event.question_index] = event.text
        }
        break
      // ...
    }
}

function getReferenceAnswer(index) {
  return referenceAnswers[index] || null
}

// 在 return 中新增
return {
  // ... 现有导出
  referenceAnswers,
  getReferenceAnswer,
}
```

---

## 边界层（前端交互边界）

### 任务 6：App.vue 按钮行增加「查看答案/用此答案作答」按钮

**文件：** `frontend/src/App.vue`

**改动：** 在 btn-row 中增加「查看答案」按钮，放置在最左侧，与发送、停止并排。点击后展开参考答案，按钮变为「用此答案作答」。

```html
<!-- App.vue 第 110-118 行的 btn-row -->
<div class="btn-row">
  <button
    v-if="!showAnswer"
    class="action-btn view-answer-btn"
    :disabled="!hasReferenceAnswer"
    @click="toggleReferenceAnswer"
  >
    {{ refAnswerLoading ? '⏳ 生成中…' : '🔍 查看答案' }}
  </button>
  <button
    v-else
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
```

**新增响应式状态：**
```javascript
const showAnswer = ref(false)
const refAnswerLoading = ref(false)
const hasReferenceAnswer = computed(() => {
  return currentIndex.value ? !!getReferenceAnswer(currentIndex.value - 1) || !!getReferenceAnswer(currentIndex.value) : false
})

function toggleReferenceAnswer() {
  showAnswer.value = true
  // 首次展开时，按钮变为「用此答案作答」
}

function submitReferenceAnswer() {
  // 用参考答案作为回答提交，触发评价
  const answer = getReferenceAnswer(currentIndex.value - 1) || getReferenceAnswer(currentIndex.value)
  if (!answer) return
  submitting.value = true
  submitAnswer(answer)  // 提交参考答案文本
  answerText.value = ''
  submitting.value = false
  showAnswer.value = false  // 提交后收起
}
```

**展开/收起逻辑：**
```javascript
function toggleReferenceAnswer() {
  showAnswer.value = !showAnswer.value
}
```

**在 question 事件时重置 showAnswer：**
```javascript
// useInterview.js handleEvent 的 question 分支中
case 'question':
  showAnswer.value = false  // 切到新题时收起答案
  // ... 原有逻辑不变
```

### 任务 7：参考答案展示区域 + 用此答案作答逻辑

**文件：** `frontend/src/App.vue`（在输入框上方或 question 气泡下方）

**设计：** 在题目气泡下方、输入框上方插入参考答案区域，使用 v-show 控制显示。

```html
<!-- 在 input-area 之前，ChatArea 之后的参考答案区域 -->
<div v-if="showAnswer && hasReferenceAnswer" class="ref-answer-panel">
  <div class="ref-answer-label">📖 参考答案</div>
  <div class="ref-answer-content">{{ getReferenceAnswer(currentIndex - 1) || getReferenceAnswer(currentIndex) }}</div>
</div>
```

**新增样式：**
```css
.ref-answer-panel {
  background: rgba(255,215,0,0.04);
  border: 1px solid rgba(255,215,0,0.1);
  border-radius: 10px;
  padding: 12px 14px;
  margin-top: 8px;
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
.view-answer-btn {
  background: rgba(255,215,0,0.12);
  color: #ffd700;
  border: 1px solid rgba(255,215,0,0.15);
}
```

### 任务 6：当前题号传递修正

**问题：** 事件中的 `index` 是 display_index（从 1 开始计数），但 `question_index`（从 0 开始）用于 referenceAnswers 的 key。需要在 App.vue 中统一用 `currentIndex`（前端接收到的 `index` 值）。

**解决方案：** `reference_answer` 事件中的 `question_index` 使用 display_index - 1 作为 key，与前端 `currentIndex` 对齐。当前 App.vue 中 `currentIndex` 已经是从 SSE 接收的 `index` 值（全维模式从 asked_before + 1 开始计数），所以 key 直接用 `currentIndex.value`。

---

## 体验层（用户体验细节）

### 交互行为定义

| 操作 | 行为 |
|------|------|
| 收到新题 | `showAnswer = false`，按钮显示「🔍 查看答案」（若未收到 reference_answer 则显示灰色「⏳ 生成中…」） |
| 点击「查看答案」 | 展开参考答案内容，**按钮变为「✅ 用此答案作答」** |
| 点击「用此答案作答」 | 将参考答案文本作为回答提交 → 触发评价 → 下一题 |
| 用户在输入框写回答 + 点「发送」 | 用自己的回答提交 → 触发评价 → 下一题（与「用此答案作答」互斥） |
| 参考答案正在生成中 | 按钮显示灰色「⏳ 生成中…」不可点击 |
| 参考答案生成失败 | 按钮不可用，不展示 |
| 收到下一题 | 重置状态：`showAnswer = false`，新题的答案重新加载 |

### 参考答案生成状态

**新增 SSE 事件：** `reference_answer_status`

```json
{"type": "reference_answer_status", "status": "generating"|"ready"|"failed", "question_index": 0}
```

可选方案：如果简单实现，可以不做状态事件，直接等 `reference_answer` 事件到达，到达前按钮显示为 loading 态。推荐简化版本。

**简化方案：** 不新增状态事件，前端收到 `reference_answer` 事件时才标记为就绪。在未收到时按钮显示「⏳ 生成中…」并 disabled。

---

## 层间依赖

- 任务 1（RoundRecord 加 reference_answer 字段）← 无依赖
- 任务 2（`generate_reference_answer` 函数）← 无依赖
- 任务 3（SSE 新增 reference_answer 事件 + 存入 round_rec）← 依赖任务 1、2
- 任务 4（存档持久化）← 依赖任务 1（字段存在即可，Pydantic 自动序列化）
- 任务 5（前端状态管理）← 依赖任务 3
- 任务 6（按钮「查看答案/用此答案作答」）← 依赖任务 5
- 任务 7（参考答案展示区域 + 用此答案作答逻辑）← 依赖任务 5、6

---

## 验证清单

### 后端验证

| # | 操作 | 预期 |
|---|------|------|
| 1 | 全维模式开始面试 | 每道题后 SSE 收到 `reference_answer` 事件 |
| 2 | 岗位模拟开始面试 | 每道题后 SSE 收到 `reference_answer` 事件 |
| 3 | 题库题（有 answer 字段） | 仍调用 LLM 生成参考答案（不从题库 answer 取，保证质量统一） |
| 4 | 空题 | `generate_reference_answer` 返回空，不发送事件 |

### 前端验证

| # | 操作 | 预期 |
|---|------|------|
| 1 | 进入面试，看到题目 | 按钮行显示「⏳ 生成中…」（灰色不可点击） |
| 2 | 收到 reference_answer 事件后 | 按钮变为「🔍 查看答案」（可点击） |
| 3 | 点击「查看答案」 | 题目下方展开参考答案内容，按钮变为「✅ 用此答案作答」 |
| 4 | 点击「用此答案作答」 | 提交参考答案 → 评价 → 下一题，答案区域收起 |
| 5 | 在答案展开时输入自己的回答 + 点「发送」 | 用自己的回答提交 → 评价 → 下一题 |
| 6 | 按下「用此答案作答」后 | session.answer 中包含参考答案文本 |
| 7 | 收到下一题 | 按钮重置为「⏳ 生成中…」 |
| 8 | 点击「停止」 | 停止面试，功能不受影响 |

### 回归验证

| # | 操作 | 预期 |
|---|------|------|
| 1 | `cd frontend && npm run build` | 构建通过 |
| 2 | 启动后端，发送测试 SSE 请求 | 流程正常，新增事件不影响原有事件 |
| 3 | 发送/停止按钮功能 | 与改动前行为一致 |
| 4 | 断点续面 | 恢复后仍正常生成参考答案 |
| 5 | 面试完成后查看历史记录 | 每道题的 `reference_answer` 字段已存档 |
| 6 | 全维模式完整面试 → 查看 data/full/ 存档 | 每个 round 包含 reference_answer |
| 7 | 岗位模拟完整面试 → 查看 data/jd/ 存档 | 每个 round 包含 reference_answer |

---

## 数据流图

```
后端 tools/flow.py                         前端 App.vue / useInterview.js
┌──────────────────┐                     ┌──────────────────────────────┐
│ yield ev_question  │ ── SSE →          │ handleEvent('question')      │
│                    │                    │  → messages.push()           │
│                    │                    │  → showAnswer = false        │
│ generate_ref()     │                    │  → refAnswerLoading = true   │
│  ┌─ LLM call ──┐  │                    │                              │
│  │ interview-   │  │                    │  btn: [🔍(disabled)生成中…]   │
│  │ answer框架   │  │                    │       [📤 发送] [🛑 停止]     │
│  └─────────────┘  │                    │                              │
│                    │                    │                              │
│ yield ref_answer   │ ── SSE →          │ handleEvent('ref_answer')    │
│  + round_rec.ref   │                    │  → referenceAnswers[i]       │
│                    │                    │  → refAnswerLoading = false  │
│ yield awaiting     │ ── SSE →          │  btn: [🔍 查看答案] 可点击     │
│                    │                    │       [📤 发送] [🛑 停止]     │
└──────────────────┘                     │                              │
                                           │  用户两条路径：               │
    ┌─────────────────────────────┐        │                              │
    │ 路径A: 点「查看答案」→      │        │                              │
    │  展开参考答案               │        │  btn: [✅ 用此答案作答]        │
    │  → 点「用此答案作答」       │        │       [📤 发送] [🛑 停止]     │
    │  → submitAnswer(参考答案)   │───────→│  ← POST /api/interview/answer │
    │  → 评价 → 下一题           │        │                              │
    ├─────────────────────────────┤        │                              │
    │ 路径B: 用户写自己的回答     │        │                              │
    │  → 点「📤 发送」           │        │  (参考答案保持展开，         │
    │  → submitAnswer(自己写的)   │───────→│   用户可参考)                │
    │  → 评价 → 下一题           │        │                              │
    └─────────────────────────────┘        │                              │
                                           │  下一题 → 重置:               │
                                           │  showAnswer = false          │
                                           │  refAnswerLoading = true     │
                                           └──────────────────────────────┘

按钮行状态机：
┌─────────────┬──────────┬──────────┐     ┌─────────────┬──────────┬──────────┐
│ ⏳ 生成中…  │ 📤 发送  │ 🛑 停止  │ → → │ 🔍 查看答案 │ 📤 发送  │ 🛑 停止  │
└─────────────┴──────────┴──────────┘     └──────┬──────┴──────────┴──────────┘
      初始状态（答案未就绪）                      点击↓
                                                  │
                                   ┌──────────────┘
                                   ▼
                        ┌──────────────┬──────────┬──────────┐
                        │ ✅ 用此答案   │ 📤 发送  │ 🛑 停止  │
                        ├──────────────┴──────────┴──────────┤
                        │ 📖 参考答案内容已展开                  │
                        └─────────────────────────────────────┘
```
