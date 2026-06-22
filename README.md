# AI 面试助手 (99-interview-bot)

基于大语言模型的智能模拟面试系统。解析简历和岗位要求（JD），动态生成定制面试题，模拟真实面试官逐轮发问与追问，面试结束后产出多维度评估报告。

## 功能亮点

- **岗位模拟** — 上传简历 + 粘贴 JD，LLM 生成 10 道针对性面试题，项目题附带深度追问
- **全维练习** — 15 个技术类目全覆盖刷题，不受题数限制，随时停止存档
- **深度追问** — 5 层迭代追问：实现细节 → 设计决策 → 权衡取舍 → 边界痛点 → 举一反三
- **智能评价** — 每题 1-5 分评分 + 亮点 + 改进建议，终期 4 维度雷达图
- **参考答案** — 出题后自动生成口语化参考答案，可查看/直接引用
- **覆盖度追踪** — 跟踪各知识类目的练习进度，优先出未覆盖的题
- **知识图谱** — 7 条技术路线图 + 245 道题目关联 + 演进关系可视化
- **断点续面** — 面试中断后可恢复，running 状态持久化

## 技术栈

| 层 | 技术 |
|---|------|
| 后端 | Python 3.11 + FastAPI + SSE 全流式 |
| 前端 | Vue 3 + Vite + 原生 CSS |
| LLM | DeepSeek（主）/ Qwen（fallback），requests 直连 |
| 数据 | JSON 文件存储（题库、存档、覆盖度） |

## 快速开始

### 1. 配置 API Key

```bash
cp config/config.example.json config/config.json
# 编辑 config/config.json，填入你的 DeepSeek 和 Qwen API Key
```

支持任何 OpenAI 兼容接口，修改 `base_url` 即可切换模型。

### 2. 启动后端

```bash
# 创建虚拟环境
python3.11 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 启动服务
python main.py
# 或: uvicorn api.app:app --host 0.0.0.0 --port 8000
```

访问 http://localhost:8000 即可使用（已内置前端构建产物）。

### 3. 前端开发（可选）

```bash
cd frontend
npm install
npx vite --host 0.0.0.0
```

## 项目结构

```
├── api/app.py             # FastAPI + SSE 端点
├── tools/
│   ├── flow.py            # 面试流程编排
│   ├── questions.py       # 智能出题
│   ├── evaluator.py       # 答案评价
│   ├── llm_client.py      # LLM 客户端（主/备双模型）
│   ├── question_bank.py   # 题库管理 + 覆盖度
│   └── knowledge_tree.py  # 知识图谱
├── schema/                # Pydantic 数据模型
├── frontend/              # Vue 3 前端源码
├── config/                # 配置文件
├── scripts/               # 工具脚本
├── tests/                 # 测试
├── data/                  # 题库 + 存档（运行时生成）
└── doc/                   # 文档
```

## 面试模式

### 岗位模拟（JD 模式）
上传简历 + 贴入 JD → 10 道题（4 项目题 + 6 基础题）→ 项目题带深度追问 → 终期评估报告

### 全维练习
选择技术类目 → 不限题数 → 逐题作答 + 即时评价 → 随时停止存档

## API 端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/start` | POST | 创建面试会话（SSE 流式响应） |
| `/api/answer` | POST | 提交答案（SSE 流式响应） |
| `/api/stop` | POST | 停止面试并存档 |
| `/api/history` | GET | 历史记录列表 |
| `/api/knowledge-graph` | GET | 知识图谱数据 |
| `/api/health` | GET | 健康检查 |

详见 [doc/API.md](doc/API.md)

## 许可证

MIT License
