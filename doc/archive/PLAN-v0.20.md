# 项目规划 — AI 面试助手
> 版本：v0.20（全维练习完成提示 + 进度显示 + 按钮布局）
> 状态：📋 规划完成，待用户确认

---

## 第一面

- **用户**：正在做全维练习的面试备考者
- **场景**：选了某类目后刷题，想知道做了多少还剩多少，全部出完时能有明确提示
- **输入**：该类目所有题目已在历史中被出过一遍（coverage 全覆盖）
- **输出**：显示"第 X/Y 题"进度 + 全部出完时友好提示 + 停止和发送按钮并排
- **约束**：不改 JD 模式任何逻辑；不改 SSE 事件类型；不改存档格式

---

## 版本可行性评估

| 改动 | 涉及文件 | 风险等级 |
|------|---------|---------|
| 全出完检测 | `tools/question_bank.py` + `tools/flow.py` | 🟢 新增函数 + 条件分支 |
| 进度字段 | `tools/flow.py` | 🟢 函数签名追加参数 |
| 前端进度展示 | `frontend/src/composables/useInterview.js` + `App.vue` | 🟢 模板新增 |
| 按钮并排 | `InputBox.vue` + `App.vue` | 🟢 CSS 布局调整 |
| 发送防重 | `App.vue` | 🟢 状态管理 |

全部 🟢 低风险，无 🔴 核心循环改动，可合为一个版本。

---

## 任务清单

### 通路层

#### 任务 1：全出完检测 — 已全覆盖的类目不循环出题

**当前代码状态：**

`tools/question_bank.py:596-630` — `get_category_questions()` 在全部已出时返回所有题（轮转）：
```python
def get_category_questions(category_name: str) -> list[dict]:
    ...
    if unasked:
        return unasked  # 优先出未出过的
    return asked        # 全部出完了，轮转               ← 当前行为
```

`tools/flow.py:188-201` — 全维模式加载题目：
```python
bank_qs = get_category_questions(category)
if not bank_qs:
    yield ev_status(f"类目「{category}」暂无题目")
for bq in bank_qs:                          # ← 轮转时也进来出题
    ...
```

**改动方案：**

① `tools/question_bank.py` 新增函数 `is_category_full(category_name)`：
```python
def is_category_full(category_name: str) -> bool:
    """判断某个类目的所有题目是否都已被出过"""
    target_id = None
    for c in CATEGORIES:
        if c["name"] == category_name:
            target_id = c["id"]
            break
    if target_id is None:
        return False
    bank = load_bank()
    coverage = _load_coverage()
    stats = coverage.get("question_stats", {})
    for q in bank:
        from tools.knowledge_tree import categorize
        if categorize(q.get("topic", "")) == target_id:
            if stats.get(q["id"], {}).get("times_asked", 0) == 0:
                return False  # 还有未出过的
    return True  # 全部已出
```

② `tools/flow.py` 在 `get_category_questions` 之后加检测：
```python
bank_qs = get_category_questions(category)
if not bank_qs:
    yield ev_status(f"类目「{category}」暂无题目")

# 新增：检测是否全覆盖（轮转态）→ 直接提示结束
from tools.question_bank import is_category_full
if is_category_full(category):
    yield ev_status(f"🎉 类目「{category}」所有题目已出完！你可以选择其他类目继续练习。")
    yield ev_done()
    return   # ← 不走后续循环，直接结束

for bq in bank_qs:   # ← 只执行到未全覆盖的类目
    ...
```

**完成标准：** 选一个 37/37 已全覆盖的类目，点击开始 → 直接显示"已出完" + 结束，不出任何题。

---

#### 任务 2：SSE question 事件携带进度数据（index / total）

**当前代码状态：**

`tools/flow.py:47-48` — ev_question 只有 text：
```python
def ev_question(text: str) -> dict:
    return {"type": "question", "text": text}
```

`tools/flow.py:219` — 发题时：
```python
yield ev_question(q_item.question)
```

**改动方案：**

① `ev_question` 签名加 index 和 total：
```python
def ev_question(text: str, index: int = 0, total: int = 0) -> dict:
    return {"type": "question", "text": text, "index": index, "total": total}
```

② 发题时传当前序号和总数：
```python
# 发题
yield ev_question(q_item.question, index=qi + 1, total=len(questions))
```

**完成标准：** SSE 流的 question 事件包含 `{"index": 3, "total": 37}` (1-indexed)。

---

#### 任务 3：前端进度显示 — "第 X/Y 题"

**当前代码状态：**

`frontend/src/composables/useInterview.js:147-149` — question 事件处理：
```javascript
case 'question':
  currentQuestion.value = event.text
  messages.push({ type: 'question', content: event.text })
  break
```

`frontend/src/App.vue:88-101` — 主内容区域：
```html
<div v-if="phase !== 'idle'" class="main-content">
  <ChatArea :messages="messages" />
  <InputBox .../>
  <div v-if="phase === 'question' && sessionId" class="stop-area">
    <button class="stop-btn" @click="handleStop">🛑 停止</button>
  </div>
</div>
```

**改动方案：**

① `useInterview.js` 新增 `currentIndex` 和 `totalQuestions`：
```javascript
const currentIndex = ref(0)
const totalQuestions = ref(0)

// 在 handleEvent 的 'question' case 中：
case 'question':
  currentQuestion.value = event.text
  currentIndex.value = event.index || 0
  totalQuestions.value = event.total || 0
  messages.push({ type: 'question', content: event.text })
  break

// 在 return 中新增：
return {
  ...,
  currentIndex,
  totalQuestions,
}
```

② `App.vue` 在 `useInterview()` 解构新增：
```javascript
const {
  phase, sessionId, messages, report, isAwaitingAnswer,
  currentIndex, totalQuestions,   // ← 新增
  ...
} = useInterview()
```

③ `App.vue` 模板加进度条：
```html
<div v-if="phase !== 'idle'" class="main-content">
  <div class="progress-bar" v-if="totalQuestions > 0">
    <span class="progress-text">第 {{ currentIndex }} / {{ totalQuestions }} 题</span>
  </div>
  <ChatArea :messages="messages" />
  ...
</div>
```

**完成标准：** 面试进行中，聊天区上方显示"第 3/37 题"文字，随轮次更新。

---

### 边界与稳定层

#### 任务 4：发送按钮防重复提交

**当前代码状态：**

`App.vue:219-222`：
```javascript
async function handleAnswer(text) {
  submitting.value = true
  await submitAnswer(text)
  submitting.value = false
}
```

`InputBox.vue:10-15` — 按钮 disabled 只依赖 text 是否为空：
```html
<button :disabled="disabled || !text.trim()" @click="send">📤 发送</button>
```

**改动方案：**

`InputBox.vue` 新增 `sending` prop：
```html
<button :disabled="disabled || sending || !text.trim()" @click="send">
  {{ sending ? '⏳ 发送中…' : '📤 发送' }}
</button>
```

```javascript
const props = defineProps(['disabled', 'sending'])
```

`App.vue` 传入 sending：
```html
<InputBox :disabled="submitting" :sending="submitting" @submit="handleAnswer" />
```

**完成标准：** 快速点击发送只提交一次，按钮显示"⏳ 发送中…"。

---

### 体验优化层

#### 任务 5：停止和发送按钮并排同风格

**当前状态：**
- 发送按钮在 InputBox 组件内（底部居中，宽 60%）
- 停止按钮在 App.vue 的 `.stop-area` 中（居中，独立一行）
- 两者不同位置、不同样式

**改动方案：**

`App.vue` 模板 — 移除独立的 stop-area，停止按钮移到输入框旁边：
```html
<template v-if="isAwaitingAnswer">
  <div class="input-area">
    <textarea
      v-model="answerText"
      :disabled="submitting"
      placeholder="输入你的回答…"
      rows="2"
      @keydown.enter.ctrl="handleEnter"
    />
    <div class="btn-row">
      <button class="action-btn stop-btn" :disabled="submitting" @click="handleStop">
        🛑 停止
      </button>
      <button class="action-btn send-btn" :disabled="submitting || !answerText.trim()" @click="handleSend">
        {{ submitting ? '⏳ 发送中…' : '📤 发送' }}
      </button>
    </div>
  </div>
</template>
```

对应的 CSS：
```css
.input-area {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid rgba(255,255,255,0.06);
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
.action-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.action-btn:hover:not(:disabled) { opacity: 0.85; }
```

注意：需要将 InputBox.vue 的 textarea 逻辑搬到 App.vue 中，或改为 App.vue 直接管理输入框和按钮。

**完成标准：** 停止和发送按钮并排，同大小同圆角，都可用。

---

## 层间依赖

```
任务 1（全出完检测）   ← 无依赖
任务 2（进度字段）     ← 无依赖
任务 3（进度展示）     ← 依赖任务 2（需要 index/total 字段）
任务 4（发送防重）     ← 无依赖
任务 5（按钮并排）     ← 无依赖
```

执行顺序：任务 1 → 任务 2 → 任务 3（串行），任务 4 + 5 可并行写。

---

## 组件接口表

| 组件 | Props（名称+类型） | Emits | 说明 |
|------|-------------------|-------|------|
| `ChatArea` | `messages: Array` | — | 不变 |
| `App.vue`（新 input-area） | — | — | 管理输入框 + 发送/停止按钮 |
| `InputBox.vue` | ⚠️ 此版本不再使用，逻辑迁移到 App.vue | — | 替换为 App.vue 内联模板 |

## 验证清单

### 后端验证

| # | 命令 | 预期 |
|---|------|------|
| 1 | `curl -s http://localhost:8000/api/health` | `{"status":"ok"}` |
| 2 | 选已全覆盖类目 → 开始 | SSE 流直接 status "已出完" + done |
| 3 | 选未全覆盖类目 → 开始 | SSE question 事件含 `"index":1,"total":37` |

### 前端验证

| # | 操作 | 预期 |
|---|------|------|
| 1 | 全维练习中 | 顶部显示"第 1/37 题"，随轮次递增 |
| 2 | 已全覆盖类目 | 直接提示"已出完"，进入 done 状态 |
| 3 | 全维练习中 | 停止和发送按钮并排，同尺寸 |
| 4 | 快速点击发送 | 只发送一次，按钮变"⏳ 发送中…" |
| 5 | 全维练习中点停止 | 正常停止并保存历史 |

### 回归验证

```bash
cd /mnt/d/myproject/99-interview-bot/frontend && npm run build
curl -s http://localhost:8000/api/health
es
预期：构建通过，服务健康
```
