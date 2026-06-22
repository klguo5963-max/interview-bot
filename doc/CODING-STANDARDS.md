# 编码规范

## 通用规范

### Python 代码风格
- 遵循 PEP 8
- 缩进 4 空格
- 行宽 ≤ 100 字符
- 类型注解：所有公开函数必须标注参数和返回类型
- 文件名：小写+下划线（`question_bank.py`）

### 文件编码
- 所有源文件使用 UTF-8
- 文件头加模块注释，标注版本和用途

### 命名规范

| 类型 | 规范 | 示例 |
|------|------|------|
| 类名 | PascalCase | `LLMClient`, `InterviewSession` |
| 函数/方法 | snake_case | `generate_question()`, `evaluate_single()` |
| 私有函数 | `_` 前缀 | `_load_coverage()`, `_ensure_bank()` |
| 常量 | UPPER_SNAKE | `FOLLOW_UP_PROMPT`, `BACKFILL_PROMPT` |
| 配置字段 | 小写字母 | `base_url`, `api_key` |
| SSE 事件函数 | `ev_` 前缀 | `ev_status()`, `ev_question()` |

## 项目结构

```
99-interview-bot/
├── main.py              # 入口（uvicorn 启动）
├── config/              # 配置文件
│   └── config.json
├── schema/              # Pydantic 数据模型
│   ├── __init__.py
│   ├── config.py        # 系统配置
│   ├── session.py       # 面试会话/状态/轮次
│   ├── interview.py     # （已废弃，移入 session.py）
│   ├── evaluation.py    # 评价模型
│   ├── question.py      # 题目模型
│   └── follow_up.py     # 追问模型
├── tools/               # 工具函数（主要业务逻辑集中在此）
│   ├── __init__.py
│   ├── flow.py          # 面试流程编排（SSE async generator）
│   ├── question_bank.py # 题库管理 + 优先级/深度分级 + 覆盖度追踪 + 答案回填
│   ├── questions.py     # LLM 出题 + 知识点/项目技术提取
│   ├── evaluator.py     # 单题评价 + 综合评价
│   ├── llm_client.py    # LLM API 调用（统一接口）
│   ├── knowledge_tree.py # 6 大维度归类
│   ├── profile.py       # 弱点画像管理
│   ├── archiver.py      # 面试存档
│   ├── exporter.py      # 面试导出（md/docx）
│   ├── file_parser.py   # 文件解析（pdf/docx）
│   └── question_parser.py # 题库文件解析（LLM 提取题目）
├── engine/              # （已废弃，功能移入 tools/flow.py）
│   └── interview_engine.py
├── agent/               # （已废弃，功能移入 tools/）
│   ├── base.py
│   ├── evaluator.py
│   └── question_generator.py
├── api/                 # FastAPI 路由
│   ├── __init__.py
│   ├── app.py           # 主应用 + SSE + CRUD 端点
│   ├── deps.py          # 依赖注入
│   └── routes.py        # 额外的路由注册
├── frontend/            # Vue 3 + Vite 前端
│   └── src/
│       ├── App.vue      # 主应用（sidebar + 面板切换 + 3 phase 状态机）
│       ├── main.js
│       ├── composables/useInterview.js  # SSE 连接 + 事件路由
│       └── components/
│           ├── ConfigPanel.vue    # 简历+JD 配置面板（含模式选择）
│           ├── ChatArea.vue       # 面试对话区（消息气泡）
│           ├── InputBox.vue       # 回答输入框 + 发送按钮
│           ├── ReportPanel.vue    # 综合评价报告
│           ├── HistoryList.vue    # 历史面试列表
│           ├── HistoryDetail.vue  # 单次面试详情
│           ├── QuestionBank.vue   # 题库浏览
│           ├── KnowledgeMap.vue   # 知识图谱（可折叠树状 + depth 分组）
│           ├── RadarChart.vue     # 六维雷达图（Canvas 自绘）
│           └── WeaknessPanel.vue  # 弱点分析
├── data/                 # 数据存储
│   ├── questions.json    # 题库
│   ├── coverage.json     # 覆盖度追踪
│   ├── profile.json      # 弱点画像
│   ├── market-analysis.md # 市场需求分析文档
│   └── YYYY-MM-DD-*.json # 面试历史记录
├── scripts/              # 工具脚本
│   ├── test_backend.py   # 全链路验证
│   ├── test_flow.py      # 流程测试
│   ├── batch_import.py   # 题库批量导入
│   └── import_large_pdf.py
├── tests/                # 测试
├── doc/                  # 文档
├── FEATURE-*.md          # 功能规划
├── PLAN-v0.X.md          # 版本规划
├── PLAN-ROADMAP.md       # 版本路线图
└── AGENTS.md             # AI 助手开发指南
```

## 编码规则

### 统一 LLM 调用

所有 LLM 调用走 `tools/llm_client.py` 的统一接口：

```python
# tools/llm_client.py
async def call(
    self,
    messages: list,
    temperature: float = 0,
    response_format: type | None = None,
) -> str | BaseModel:
    """统一 LLM 调用，支持结构化输出
    Args:
        messages: OpenAI 格式消息
        temperature: 温度（确定性任务=0）
        response_format: Pydantic model 类（指定后返回结构化对象）
    Returns:
        未指定 response_format 时返回文本，指定时返回 model 实例
    """
```

### 确定性工程（第9章）

1. **Prompt 集中管理** — 所有 Prompt 定义在各模块顶部
2. **temperature=0** — 出题、评价、判断等任务
3. **输出提取** — 不使用 `output_type` 时，用三连试提取 JSON
4. **安全校验** — LLM 返回的结构化数据必须校验字段完整性
5. **纠错回路** — 格式不对时，带错误信息重试，最多 3 次

```python
# 纠错回路模式
MAX_RETRIES = 3
for attempt in range(MAX_RETRIES):
    try:
        raw = await call_llm(messages, model)
        result = parse_structured_output(raw)
        return result
    except ValidationError as e:
        if attempt < MAX_RETRIES - 1:
            messages.append({"role": "user",
                "content": f"格式不对：{e}。请严格按照要求的格式输出。"})
        else:
            raise
```

### 契约式接口（第10章）

1. **类型标注** — 所有公开函数有完整的参数和返回类型
2. **自定义异常** — 不同错误类型有独立异常类
3. **依赖注入** — 构造函数显式传入配置，不从全局环境变量隐式读取

### 爆炸半径控制（第11章）

每次修改前执行：
```bash
git diff --stat              # 看清改了哪些文件
grep -rn "改动的函数名"       # 找所有调用方
python3 scripts/test_backend.py  # 全链路验证
```

### 事件溯源（第13章）

每次 LLM 调用记一条日志（输入/输出/耗时/重试次数）。

### 爆炸半径控制（第11章）

每次修改前执行：
```bash
git diff --stat              # 看清改了哪些文件
grep -rn "改动的函数名"       # 找所有调用方
python3 scripts/test_backend.py  # 全量回归
```

不改完这些不算完成。

## 前沿端编码规范

- 不使用任何外部 CDN 资源（Google Fonts 被墙）
- 暗色主题，使用 CSS 全局变量管理颜色
- AI 发言内容用 Vue 模板自动转义（不用 innerHTML）

### Vue 3 常见陷阱（编码前必读）

1. `defineProps()` 返回 props 对象，不是单个 prop 值
```javascript
// ❌ 错误：const loading = defineProps(['loading']) → loading = { loading: false } ← 对象永远是 truthy
// ✅ 正确：const props = defineProps(['loading']) → 模板中直接使用 loading（Vue 自动暴露 prop 名）
```

2. `app.mount("/", StaticFiles(...))` 必须在所有 API 路由之后注册，否则截获 API 请求返回 405。

## 异常处理

| 场景 | 处理 |
|------|------|
| LLM 超时 | 抛出异常，上层提示"稍后重试" |
| LLM 格式错误 | 重试（带错误信息），3 次失败后抛异常 |
| 文件解析失败 | 返回友好错误提示，不崩 |
| 空输入 | 返回 400 + 明确提示 |
| 会话不存在 | 返回 404 |

## 测试规范

- 使用 `pytest-asyncio` 测试异步函数
- 全链路验证：`python3 scripts/test_backend.py`
- 版本发布前全量回归
- 依赖锁定在 `requirements.txt`（用 `==` 不用 `>=`）
