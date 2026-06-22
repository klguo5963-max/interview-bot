# 技术选型

## 架构概览

```
用户浏览器           FastAPI 后端              LLM API
    │                     │                      │
    │   Fetch / POST       │  结构化输出请求        │
    ├─────────────────────► ├─────────────────────► DeepSeek/Qwen
    │                      │                      │
    │    JSON 响应          │   Pydantic 校验      │
    │◄─────────────────────┤◄──────────────────────┤
    │                      │
```

## 后端

| 组件 | 选型 | 理由 |
|------|------|------|
| Web 框架 | FastAPI | 原生 async 支持，自动 OpenAPI 文档 |
| 服务器 | uvicorn | FastAPI 标准搭配 |
| LLM 客户端 | requests 直连 OpenAI 兼容接口 | DeepSeek/Qwen 均兼容，比 openai SDK 轻量，避免版本冲突 |
| 结构化输出 | Pydantic v2 | 类型校验 + JSON schema 生成 + model_validate_json |
| 配置管理 | Python dataclass + JSON 配置文件 | 简单，无需 yaml 依赖 |
| 文件解析 | PyMuPDF (fitz) + python-docx | PDF/DOCX 文本提取 |
| HTTP 表单 | python-multipart | FastAPI 文件上传支持 |
| 测试 | pytest + pytest-asyncio | 异步测试支持 |

## 前端

| 组件 | 选型 | 理由 |
|------|------|------|
| 页面构建 | Vue 3 + Vite 6 | 响应式组件，无需手动操作 DOM，组件化开发 |
| 设计系统 | Linear/Vercel 暗色风格 | 与狼人杀项目一致的设计语言 |
| API 请求 | 原生 fetch | 无额外依赖 |
| SSE 客户端 | fetch + ReadableStream | 浏览器原生流式读取，不再依赖 XMLHttpRequest |

## LLM 配置

| 模型 | 用途 |
|------|------|
| DeepSeek Chat (deepseek-chat) | 主模型：出题、面试对话、评价 |
| Qwen (qwen-max) | 备选模型（DeepSeek 不可用时降级） |

## Harness 工程实践

| 实践 | 对应章节 | 本项目中落地方式 |
|------|---------|----------------|
| 确定性工程 | 第9章 | 所有 LLM 调用用 Pydantic output_type 约束格式 + 三连试提取 JSON |
| 契约式接口 | 第10章 | 所有公开函数加类型标注 + 自定义异常类 + 依赖显式注入 |
| 爆炸半径控制 | 第11章 | 每次改前 git diff --stat + grep 调用方 + 全量测试 |
| 多级降级 | 第12章 | 每个外部依赖有降级方案（LLM/文件解析/知识库） |
| 事件溯源 | 第13章 | 每次 LLM 调用记 JSONL 日志（输入/输出/耗时） |
| 上下文工程 | 第14章 | Prompt 分系统层/知识层/任务层三层结构 |
| 时间维度 | 第15章 | 回归基线测试 + 依赖版本锁定 |
| 状态管理 | 第16章 | 面试流程状态机：idle→ready→in_progress→finished |
| 安全与权限 | 第17章 | LLM 输出格式校验 + 输入脱敏 |

