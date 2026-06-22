# Prompt 模板设计（v0.16 版）

> 本文档反映 `tools/questions.py`、`tools/evaluator.py`、`tools/flow.py`、`tools/question_bank.py` 中的 Prompt 设计。
> 所有 Prompt 遵循第14章上下文工程的三层结构：系统层 + 知识层 + 任务层。

## 设计原则

1. **三层结构**：系统层（角色/约束）→ 知识层（动态注入）→ 任务层（当前请求）
2. **结构化输出**：所有 Prompt 要求 JSON 格式输出，通过 Pydantic `output_type` 约束
3. **temperature=0**：出题、评价等确定性任务，不需要创意
4. **纠错回路**：输出格式不对时带批改意见重试

## 1. 出题 Prompt（tools/questions.py）

### 系统层

```
你是一位资深技术面试官，擅长根据岗位要求和技术知识点出题。
```

### 知识层

```
背景信息：{background}（简历+JD）
知识点清单：{knowledge_points}（LLM 从简历+JD 提取的技术方向）
```

### 约束

- 每道题包含「问题」和「参考答案」两部分
- 题目有层次：基础题考概念→进阶题考原理和最佳实践
- 题量 3-5 道，覆盖给定知识点
- 中文出题，口语化表达，搭配专业名词
- 参考答案像面试中口头叙述一样自然
- 题目和答案都不要出现代码，用文字描述

### 输出格式

```json
{
  "questions": [
    {"question": "请解释...", "answer": "这是...的原理...", "topic": "...", "priority": "P0"}
  ]
}
```

## 2. 知识点提取 Prompt（tools/questions.py extract_topics）

### 系统层

```
你是一位技术招聘专家，擅长从简历和岗位描述中提取面试需要考察的知识点。
```

### 约束

- 每个知识点必须严格来自岗位描述中明确列出的技术要求
- 优先提取岗位的核心技术领域
- 输出 3-6 个知识点
- 用中文输出，每行一个

## 3. 项目技术提取 Prompt（tools/questions.py extract_project_tech）

从自我介绍中提取项目名称和技术栈，用于追问上下文。

### 深度分析 Prompt（v0.14+ — tools/questions.py analyze_project_deep）

```text
你是一位技术面试官，正在深度分析候选人的简历项目。
请从简历中提取每个项目的深度信息：

项目名称、技术栈、系统架构、关键设计决策（为什么不选其他方案）、
规模和约束条件（QPS/延迟/用户量）、核心挑战、候选人的角色。

输出 JSON: {"projects": [...]}
```

输出用于全项目题生成（`generate_project_questions`）和关键词深度追问。

## 4. 深度追问 Prompt（v0.14+ — tools/flow.py DEEP_FOLLOW_UP_PROMPT）

### 知识层（动态注入）

```text
候选人刚才回答了：{answer}
他的回答中提到了以下关键词：{extracted_keywords}
```

### 追问方向

1. 技术细节深挖：针对他提到的技术名词，问更具体的实现
2. 技术选型对比：为什么用这个不用别的
3. 局限性/痛点：这个方案有什么缺点，遇到什么问题
4. 拓展延伸：如果场景变化，方案怎么调整

### 输出格式

```json
{"follow_ups": ["追问1", "追问2"]}
```

## 5. 单题评价 Prompt（tools/evaluator.py evaluate_single）

### 系统层

```
你是一位资深技术面试官，擅长对候选人的回答进行量化评估和改进指导。
```

### 评分标准

| 分数 | 标准 |
|------|------|
| 1分 | 完全偏离方向或基本未作答 |
| 2分 | 触及部分要点但核心理解有偏差 |
| 3分 | 核心思路基本正确，但缺少场景化意识 |
| 4分 | 核心思路正确，有自己的场景化思考 |
| 5分 | 思路清晰正确，展现出场景化意识和实践经验 |

### 输出格式

```json
{
  "score": 4,
  "highlights": "回答亮点...",
  "missing_points": "缺失要点...",
  "improvement": "导师级复盘建议..."
}
```

## 6. 综合评价 Prompt（tools/evaluator.py evaluate_all）

### 评估维度（仅 JD 模式）

1. 岗位匹配度（0-100）
2. 技术深度（0-100）
3. 沟通与逻辑（0-100）
4. 抗压与临场（0-100）

### 输出格式

```json
{
  "overall_score": 75,
  "dimensions": [{"name": "岗位匹配度", "score": 80, "summary": "..."}],
  "qa_evaluations": [{"question": "...", "score": 4, "highlights": "...", "..."}],
  "final_verdict": "待定",
  "salary_fit": "市场薪资的 75%",
  "improvement_tips": ["建议深入学习..."]
}
```

## 7. 答案回填 Prompt（tools/question_bank.py BACKFILL_PROMPT）

```
你是一位AI面试导师考官，请综合候选人的回答和你的评价意见，生成一份适合面试准备的完整参考答案。

题目：{question}
候选人回答：{answer}
评分：{score}/5
回答亮点：{highlights}
可补充方向：{missing_points}
导师建议：{improvement}

要求：
- 参考答案要完整、准确
- 包含候选人回答中的正确部分
- 补充候选回答中遗漏的要点
- 语言自然，适合口头表述
- 直接输出答案内容，不要前缀
```

## 8. 深度分类 Prompt（tools/question_bank.py 兜底）

当关键词匹配无法确定题目深度等级时，调用 LLM 批量分类：

```
system: 你是一位AI面试题分类专家。请判断每道面试题对应的知识深度等级。
L1=概念理解（定义/原理/基本流程）
L2=应用实践（选型/实现/搭建）
L3=原理深挖（机制细节/对比/调试）
L4=优化进阶（高阶优化/前沿方案/架构）

为每道题输出 depth 1-4。
```

## 9. 全项目题 Prompt（v0.14+ — tools/questions.py PROJECT_QUESTION_PROMPT）

### 系统层

```text
你是一位资深技术面试官，正在针对候选人的项目经验进行深度面试。
```

### 题型分配

1. 项目实现题（2道）：考察项目具体实现细节
2. 技术选型题（2道）：考察技术决策能力
3. 拓展联系题（1道）：考察应变和知识面

### 输出格式

```json
{"questions": [{"question": "...", "topic": "...", "question_type": "implementation", "priority": "P0"}]}
```

question_type 取值：implementation | technology_selection | expansion

## Prompt 版本管理

| 版本 | 变更 | 版本号 |
|------|------|--------|
| v0.1 | 初始创建：5 类 Prompt 模板 | v0.1 阶段 |
| v0.9 | 出题 Prompt 增加 priority 输出 | v0.9 |
| v0.10 | 追问 Prompt 增加项目深度策略 | v0.10 |
| v0.12 | 新增答案回填 Prompt（BACKFILL_PROMPT） | v0.12 |
| v0.13 | 新增深度分类 Prompt | v0.13 |
| **v0.14** | **替换追问为关键词深度追问 Prompt；新增深度分析 Prompt；新增全项目题 Prompt** | **v0.14** |

**原则**：每次修改 Prompt 保留旧版本号，出问题时能秒回退。
