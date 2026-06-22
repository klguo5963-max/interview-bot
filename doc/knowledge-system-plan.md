# AI 面试助手 — 知识体系重构规划
> 目标：从「零散面试题」到「结构化知识体系」
> 核心理念：问题驱动 → 方案对比 → 演进脉络 → 深度理解

---

## 一、核心思路

### 当前问题
- 15 个类目是扁平的，没有技术演进脉络
- 每道题是孤立的，没有上下文和对比
- 用户走马观花，记不住

### 重构方向：三层知识结构

```
第一层：技术路线图（Roadmap）
  ├── 一条主线：NLP 技术演进 (N-gram → BERT → GPT → Agent)
  ├── 每条支线：深度学习演进、ML 演进、工程架构演进
  └── 展示：时间线 + 关键里程碑 + 解决的问题

第二层：类目知识树（Category Tree）
  ├── 每个类目下的知识点分层
  ├── L1 概念理解 → L2 应用实践 → L3 原理深挖 → L4 优化进阶
  └── 展示：树形结构 + 进度条 + 展开详情

第三层：知识点卡片（Knowledge Card）
  ├── 背景：这个技术解决了什么历史问题
  ├── 原理：核心思想 + 关键公式/架构图
  ├── 对比：与同类方案的区别、优劣、适用场景
  ├── 演进：这个技术后来被什么替代/改进，为什么
  ├── 实战：面试回答要点 + 项目落地经验
  └── 关联：相关知识点链接
```

---

## 二、技术路线图（第一层）

### NLP 与大模型主线（面试最核心）

```
1990s-2010        2013-2014      2015-2017       2018           2019-2021      2022-2023       2024+

统计方法           神经表示       序列建模       预训练时代     大规模预训练    对话/指令时代    智能体时代
│                  │              │              │              │              │              │
├─ 词袋模型        ├─ Word2Vec    ├─ TextCNN     ├─ BERT        ├─ GPT-2/3     ├─ ChatGPT     ├─ Agent
├─ TF-IDF          ├─ GloVe       ├─ TextRNN     ├─ XLNet       ├─ T5          ├─ GPT-4       ├─ MCP
├─ BM25            ├─ FastText    ├─ LSTM/GRU    ├─ RoBERTa     ├─ BART        ├─ Claude      ├─ Tool Use
├─ N-gram          └─ 词向量      ├─ Seq2Seq     ├─ ALBERT      ├─ GPT-3       ├─ Qwen        ├─ RAG
└─ 统计语言模型    └─ Attention   ├─ ELMo        ├─ ELECTRA     ├─ ChatGLM     ├─ LLaMA       └─ Multi-Agent
                                   └─ Transformer └─ MT-DNN      ├─ ERNIE       └─ 对齐(RLHF)  └─ 推理扩展
                                                                 └─ 规模法则   └─ SFT/DPO
```

### 每条技术的「问题-方案-新问题」链条

每项技术按以下格式梳理：

```
[技术名] (年份)
├── 解决了什么问题: 
│   └─ 之前方案做不到的
├── 核心思想/架构: 
│   └─ 一句话 + 关键结构
├── 相比前代的优势:
│   └─ 具体改进点
├── 带来了什么新问题:
│   └─ 这个方案的局限性
├── 被谁改进/替代:
│   └─ 后继方案
└── 面试要点:
    └─ 常见的追问方向
```

---

## 三、类目知识树（第二层）

### 15 个类目当前覆盖度评估

| 类目 | 题数 | 深度覆盖度 | 需补充 |
|------|------|-----------|--------|
| 大模型原理 | 83 | ⚠️ 有题但缺演进脉络 | 补充 Transformer→GPT→ChatGPT 演进链 |
| 微调与对齐 | 44 | ⚠️ 有 LoRA 缺对比 | 补充 PEFT 全系列对比表 |
| 推理与部署 | 42 | ⚠️ 缺模型压缩对比 | 补充量化/蒸馏/裁剪对比 |
| 训练与优化 | 19 | ❌ 题太少 | 补充并行策略/混合精度/梯度累积 |
| 大模型输入表示 | 70 | ⚠️ 缺位置编码演进 | 补充 RoPE/ALiBi 对比 |
| 其余 10 个 | 各 12-77 | 基本覆盖 | 按需补充 |

### 知识点卡片格式（第三层）

每个知识点卡片包含以下字段：

```yaml
id: transformer-attention
title: 自注意力机制 (Self-Attention)
category: 大模型原理
depth: L2
timeline: 2017
evolves_from: seq2seq + attention
evolves_to: sparse attention / flash attention

solves: 
  - RNN 无法并行计算
  - 长距离依赖难捕捉
  - seq2seq attention 是外挂式，非内生

core_idea: |
  每个 token 与所有 token 计算关联权重，
  用权重加权聚合上下文信息。
  核心公式：Attention(Q,K,V) = softmax(QK^T/√d)V

vs_alternatives:
  - RNN: 串行计算，长序列难；Attention 并行，全局建模
  - CNN: 局部感受野；Attention 全局感受野
  - 复杂度: O(n²) vs RNN O(n) vs CNN O(kn)

new_problems:
  - O(n²) 复杂度，长序列昂贵 → FlashAttention
  - 没有位置信息 → 位置编码
  - 深层堆叠训练不稳定 → Pre-LN / Residual

interview_tips:
  - 手撕 Attention 公式
  - Q/K/V 为什么拆三个矩阵
  - 为什么除以 √d
  - 与 CNN/RNN 的优缺点对比

related: [position-encoding, multi-head-attention, flash-attention]
```

---

## 四、实施路线

### ✅ Phase 2：按演进路线组织现有题目（已完成）
产出：每个知识点卡片关联到题库中的题目
形式：为现有题目打 timeline / evolves_from / related 标签
结果：`data/question_tags.json` — 245 道题关联到 7 条主线

### ✅ Phase 3：补全缺失的知识点卡片（已完成）
产出：5 张缺失技术节点的知识点卡片
位置：`doc/roadmap/cards/`

| 卡片 | 主线 | 说明 |
|------|------|------|
| `adapter.md` | 微调演进 | Adapter (2019) 架构与对比 |
| `prefix-tuning.md` | 微调演进 | Prefix Tuning (2021) 架构与对比 |
| `prompt-tuning.md` | 微调演进 | Prompt Tuning (2021) 架构与对比 |
| `qlora.md` | 微调演进 | QLoRA (2023) NF4 量化+LoRA |
| `orpo.md` | 对齐演进 | ORPO (2024) 单阶段对齐 |

### Phase 4：前端知识图谱增强（待开始）
产出：知识图谱按时间线排列、显示演进关系、知识点有展开卡片
形式：在现有 KnowledgeMap 基础上增加层级展开

---

## 五、首先产出的技术路线图

按你要求，先从**技术演进路线图**开始。第一期覆盖以下主线：

1. **NLP 文本表示演进**：词袋 → TF-IDF → Word2Vec → ELMo → BERT
2. **序列建模演进**：RNN → LSTM → Transformer → GPT
3. **预训练范式演进**：BERT (encoder) → T5 (encoder-decoder) → GPT (decoder)
4. **微调范式演进**：Full Fine-tune → PEFT (Adapter/LoRA/Prefix Tuning)
5. **模型对齐演进**：SFT → RLHF → DPO → ORPO
6. **检索增强演进**：BM25 → Dense Retrieval → RAG → Agentic RAG
7. **推理部署演进**：原生 → 量化(PTQ/QAT) → 蒸馏 → vLLM/PagedAttention

每条主线单独成文档，附对比表和演进脉络图。
