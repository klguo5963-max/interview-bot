# DeepSeek 系列模型演进技术路线图

> 从 Dense 7B 到 671B MoE：以 MoE 架构创新、极致训练效率和 RL 推理驱动为主线。
> 核心矛盾：**如何在极低训练成本下，通过架构创新（MLA/MoE/FP8/MTP）逼近并超越顶尖闭源模型？**

---

## 目录

1. [DeepSeek LLM（2024.01）](#deepseek-llm202401)
2. [DeepSeek-V2（2024.05）](#deepseek-v2202405)
3. [DeepSeek-Coder-V2（2024.06）](#deepseek-coder-v2202406)
4. [DeepSeek-V3（2024.12）](#deepseek-v3202412)
5. [DeepSeek-R1（2025.01）](#deepseek-r1202501)
6. [DeepSeek-V4（2025.04-）](#deepseek-v4202504-)
7. [演进全景图](#演进全景图-1)
7. [面试高频题汇总](#面试高频题汇总-1)

---

## DeepSeek LLM（2024.01）

**背景/解决了什么问题：**

2023 年底，开源大模型训练细节普遍不透明。DeepSeek 选择公开完整训练流程（包括中间 checkpoint 和 Scaling Law 实验），为社区提供可复现的参考基线。

**核心思想（一句话）：**

标准 Dense LLaMA-style 架构，7B/67B 双尺寸，在 2T token 上训练，公开所有中间结果和 Hyperparameter 选择 — 用透明性建立信任。

**架构要点：**

1. **标准架构**：LLaMA-style，Pre-norm RMSNorm，SwiGLU 激活，RoPE 位置编码
2. **7B**：MHA（Multi-Head Attention），32 层，4096 hidden
3. **67B**：GQA（Grouped Query Attention），95 层，8192 hidden
4. **上下文**：4096 token（初期）
5. **训练**：2T tokens，Multi-step LR schedule（warmup → constant → decay）

```
训练数据：2T tokens（中英为主）
预训练 → SFT → RLHF（Chat 版本）
```

**对比分析：**

| 维度 | DeepSeek-67B | LLaMA-2-70B | Qwen-72B |
|------|-------------|------------|---------|
| 注意力 | GQA | GQA | MHA |
| 中文能力 | 强 | 弱 | 强 |
| MMLU | 71.1 | 68.9 | 77.4 |
| HumanEval | 73.78 | 29.9 | 35.4 |
| 透明度 | 极高（公开 checkpoints） | 中 | 中 |

**带来的新问题：**

1. **标准架构天花板**：Dense 架构在 70B 级别接近性能瓶颈，继续扩大代价极高
2. **推理成本**：67B Dense 模型的全参数推理延迟高、显存占用大
3. **上下文限制**：4096 token 无法处理长文档和长对话

**演进去向：**
→ **DeepSeek-V2**（MoE + MLA，解决推理成本和架构瓶颈）

**论文/参考：**
- arXiv:2401.02954 — DeepSeek LLM Technical Report

---

## DeepSeek-V2（2024.05）

**背景/解决了什么问题：**

Dense 大模型推理成本高（KV Cache 巨大），MoE 虽然减少激活参数但 KV Cache 问题仍然存在。DeepSeek-V2 提出 MLA（Multi-head Latent Attention）从根本上压缩 KV Cache，配合优化的 MoE 实现极致效率。

**核心思想（一句话）：**

MLA 将 KV Cache 压缩到低维潜在空间（压缩比 93.3%），DeepSeekMoE 细粒度专家 + 共享专家隔离，236B/21B 以 1/5 激活量达到 70B Dense 级别性能。

**架构详解：**

**MLA（Multi-head Latent Attention）：**

```
传统 MHA：Q, K, V = W_Q(x), W_K(x), W_V(x)  → KV Cache = 2 × d_model
MLA：     c = W_DKV(x)                        → KV Cache = d_latent（<< d_model）
          K, V = W_UK(c), W_UV(c)              （推理时从 c 解码，不存储完整 K, V）
```

- KV Cache 压缩 93.3%：从 2 × 95 × 8192 缩减到 95 × 512
- 推理时只存储压缩后的 latent vector，Attention 计算时实时解码

**DeepSeekMoE：**

```
总专家：160 个（2 共享 + 158 路由）
激活专家：8 个（2 共享 + 6 路由 Top-K）
细粒度分割：每个专家维度缩小，数量增加
负载均衡损失：辅助平衡项，防止路由崩塌
```

**对比分析：**

| 维度 | DeepSeek-V2 | Mixtral 8x7B | Qwen2-57B-A14B |
|------|-----------|-------------|----------------|
| 总参数 | 236B | 47B | 57B |
| 激活参数 | 21B | 13B | 14B |
| KV Cache 压缩 | MLA（93.3%） | 无压缩 | 无压缩 |
| 专家数 | 160 | 8 | 64 |
| 训练成本 | 降低 42.5% | — | — |
| MMLU | 78.5 | 70.6 | 79.4 |
| 代码 HumanEval | 48.8 (base) | 40.2 | 76.6 |

**带来的新问题：**

1. **MLA 训练稳定性**：低秩压缩的可训练性挑战，需要特别的初始化策略
2. **MoE 通信开销**：160 个专家分布多卡，all-to-all 通信成为瓶颈
3. **负载均衡调参**：2 共享 + 6 路由 vs 8 路由 —— 共享专家的比例是超参数敏感项

**演进去向：**
→ **DeepSeek-Coder-V2**（在 V2 基座上继续预训练代码）
→ **DeepSeek-V3**（更极致的 MoE + 训练效率）

**论文/参考：**
- arXiv:2405.04434 — DeepSeek-V2 Technical Report

---

## DeepSeek-Coder-V2（2024.06）

**背景/解决了什么问题：**

开源代码模型在覆盖语言广度（通常 < 100 种编程语言）和专业级编程能力上明显落后于 GPT-4。DeepSeek-Coder-V2 基于 V2 的 MoE 架构，通过代码数据继续预训练，实现 338 种编程语言的覆盖。

**核心思想（一句话）：**

DeepSeek-V2 基座 + 6T 代码 token 继续预训练，无需从零训练，验证了 MoE 架构在领域特化中的迁移能力。

**架构要点：**

1. **基座复用**：从 DeepSeek-V2 checkpoint 开始，而非随机初始化
2. **代码数据**：6T token 的 GitHub + Stack Overflow + 各语言文档
3. **语言覆盖**：338 种编程语言，是目前最广的覆盖范围
4. **上下文**：128K，支持长代码文件和大项目理解

**对比分析：**

| 维度 | Coder-V2-236B | GPT-4-Turbo | CodeLlama-70B |
|------|-------------|------------|---------------|
| 语言覆盖 | 338 | ~100+ | ~20 |
| HumanEval | 90.2 | 87.1 | 67.8 |
| LiveCodeBench | 43.4 | ~45 | — |
| MATH | 75.7 | 72.2 | — |
| 通用 MMLU | 79.2（保留） | 86.4 | 68.5 |

**带来的新问题：**

1. **代码专精 vs 通用退化**：继续预训练 6T 代码 token 后，通用对话能力有细微退化
2. **大规模代码数据质量**：338 种语言中，主流语言数据质量高但小众语言噪声大

**演进去向：**
→ **DeepSeek-V3**（更大的 MoE，融合 V2 + Coder-V2 的经验）

**论文/参考：**
- arXiv:2406.11931 — DeepSeek-Coder-V2 Technical Report

---

## DeepSeek-V3（2024.12）

**背景/解决了什么问题：**

如何以极低成本（~$5.5M）训练一个 671B 参数的 MoE 模型，同时达到 GPT-4o / Claude 3.5 的水平？DeepSeek-V3 通过三项核心创新给出了答案。

**核心思想（一句话）：**

671B MoE（256 专家 × 37B 激活）+ FP8 训练 + Multi-Token Prediction + DualPipe 并行 —— 以不到同行 1/10 的成本达到 SOTA。

**架构详解：**

**1. FP8 混合精度训练（首次在 671B 级别验证）**

```
前向传播：FP8（大部分矩阵乘法）
反向传播：FP8（梯度） + BF16（Master Weights）
关键层：Attention Softmax / LayerNorm 保持 FP32 精度
Block-wise quantization：按 block 分组量化，避免 outlier 影响
```

**2. Multi-Token Prediction（MTP）**

```
输入：x
输出：y₁, y₂, y₃, y₄（同时预测 4 个 token）
→ 每个额外预测头一个独立的 Transformer Block
→ 推理加速：MTP heads 转为 Speculative Decoding
→ 训练增强：额外预测任务提升模型对未来 token 的感知
```

**3. Auxiliary-Loss-Free Load Balancing**

```
传统 MoE：需要辅助负载均衡损失 → 强加负载约束 → 可能影响模型质量
V3：通过动态偏置项（bias）调整路由，无需额外损失函数
     → 每个 expert 维护 bias，负载高的 expert bias -= γ，负载低的 bias += γ
```

**4. DualPipe 双向流水线并行**

```
传统 1F1B：GPU 空闲等待时间 ~50%
DualPipe：前向 + 后向双向交错填充 → 管线气泡几乎为零
         结合跨节点 all-to-all 通信与计算重叠
```

**对比分析：**

| 维度 | DeepSeek-V3 | GPT-4o | Claude 3.5 Sonnet |
|------|-----------|--------|-------------------|
| 总参数 | 671B | ~1.8T (推测) | — |
| 激活参数 | 37B | — | — |
| 训练成本 | ~$5.5M | ~$100M+ | — |
| MMLU | 88.5 | 88.7 | 88.7 |
| MATH-500 | 90.2 | 76.6 | 78.3 |
| AIME 2024 | 39.2 | 9.3 | 16.0 |
| Arena-Hard | 85.5 | — | 85.2 |

**带来的新问题：**

1. **FP8 训练精度损失**：某些注意力模式和长序列下 FP8 累积误差需要持续监控
2. **MTP 质量 vs 速度**：同时预测 4 token 对训练有利但推理时 Speculative Decoding 命中率 ~80%
3. **专家路由退化**：在分布外 (OOD) 数据上，专家使用模式可能与训练时不同

**演进去向：**
→ **DeepSeek-R1**（在 V3 上做 RL 推理增强）

**论文/参考：**
- arXiv:2412.19437 — DeepSeek-V3 Technical Report

---

## DeepSeek-R1（2025.01）

**背景/解决了什么问题：**

OpenAI o1 证明了 RL 驱动的推理链（CoT）可以大幅提升数学/代码/科学推理能力，但其实现完全闭源。DeepSeek-R1 首次开源了完整的 RL 推理训练流程。

**核心思想（一句话）：**

R1-Zero 验证了纯 RL（无 SFT）即可涌现推理能力；R1 通过四阶段训练管线（冷启动 SFT → RL 推理 → 拒绝采样 → RL 全场景）实现 SOTA 推理 + 可读性。

**训练管线详解：**

```
R1-Zero（概念验证）：
  DeepSeek-V3-Base + GRPO + Rule-based Reward（无 SFT）
  → 模型自发涌现：自我验证、反思、长时间 CoT
  → 问题：输出可读性差，语言混乱

R1（完整训练）：
  阶段1：Cold-Start SFT — 数千条高质量 CoT 数据微调
  阶段2：RL for Reasoning — GRPO，规则奖励（数学用 exact match，代码用 test case pass）
  阶段3：Rejection Sampling — 用阶段2模型生成大量推理样本，规则过滤保留正确样本
  阶段4：RL for All Scenarios — GRPO + 规则奖励 + 有用性/无害性奖励模型
```

**GRPO（Group Relative Policy Optimization）：**

```
传统 PPO：需要 4 个模型（Policy / Reference / Critic / Reward）
GRPO：    只需 2 个模型（Policy / Reference）
           每个 prompt 生成 G 个输出 → 组内相对优势 = (R - mean) / std
           训练效率提升 ~2×
```

**蒸馏：**

```
R1 生成 800K 高质量推理样本
  → SFT 蒸馏到 Qwen2.5-1.5B / 7B / 14B / 32B / 70B
  → 蒸馏 32B 模型在 AIME 上达到 72.6%，超越 o1-mini 的 63.6%
```

**对比分析：**

| 维度 | R1-671B | o1 | o1-mini | R1-Distill-32B |
|------|--------|----|---------|---------------|
| AIME 2024 | 79.8 | 79.2 | 63.6 | 72.6 |
| MATH-500 | 97.3 | 96.4 | 90.0 | 94.3 |
| Codeforces | 96.3%ile | 96.6%ile | 93.4%ile | — |
| 开源 | MIT | ✗ | ✗ | MIT |

**带来的新问题：**

1. **过度推理**：简单问题也输出长篇 CoT，浪费 token
2. **多层推理的"坍塌"**：极长推理链 (>10K tokens) 的中后段质量下降
3. **蒸馏上限**：蒸馏模型无法超越教师模型（R1）的推理能力上限
4. **推理延迟**：CoT 使延迟增加 5-20 倍，不适合实时场景

**演进去向：**
→ 预期 DeepSeek-V4 会内建推理能力，融合思考/非思考双模式

**论文/参考：**
- arXiv:2501.12948 — DeepSeek-R1 Technical Report

---

## 演进全景图

```
2024 Q1              2024 Q2-Q3             2024 Q4              2025 Q1
──────────────────────────────────────────────────────────────────────────────

DeepSeek LLM ──→ DeepSeek-V2 ──→ DeepSeek-V3 ──→ DeepSeek-R1
   7B/67B         236B MoE          671B MoE         RL推理
   Dense          MLA + MoE         FP8 + MTP        R1-Zero → R1
                         蒸馏 1.5B-70B
                         │
                         └─→ DeepSeek-V4
                              内建推理 + Agent 增强
                              Agent 增强
   2T tokens      8.1T tokens       14.8T tokens     蒸馏 1.5B-70B
                   │
                   └─→ DeepSeek-Coder-V2
                        236B MoE + 6T 代码 tokens
                        338 编程语言
                   
                   
技术主线：
  MHA/GQA → MLA（KV Cache 93.3% 压缩） → 极致 MoE（256 experts）
  BF16 → FP8 混合精度（首次 671B 验证）
  单 token → Multi-Token Prediction（4 tokens）
  辅助损失 → Auxiliary-Loss-Free 负载均衡
  PPO → GRPO（Group Relative Policy Optimization）
  SFT → 纯 RL 涌现推理（R1-Zero） → 四阶段管线（R1）
```

---

## 面试高频题汇总

1. **MLA（Multi-head Latent Attention）的核心原理是什么？KV Cache 压缩 93.3% 是如何实现的？与传统 MHA 和 GQA 对比，在推理效率和模型质量上各有何优劣？**
2. **DeepSeek-V3 的 FP8 混合精度训练是如何在 671B 规模实现的？Block-wise quantization 和细粒度 scaling 分别解决了什么问题？**
3. **Multi-Token Prediction（MTP）同时预测 4 个 token，对训练和推理各有什么影响？为什么 MTP heads 可以转为 Speculative Decoding？**
4. **Auxiliary-Loss-Free Load Balancing 对比传统辅助损失方案，如何在不牺牲模型质量的前提下实现负载均衡？**
5. **R1-Zero 验证了「纯 RL 无 SFT 即可涌现推理能力」。从 RL 角度解释：为什么 GRPO + Rule-based Reward 能驱动模型自发学会反思和验证？**
6. **DeepSeek-R1 的四阶段训练管线：Cold-Start SFT → RL Reasoning → Rejection Sampling → RL All-Scenarios，每阶段的设计动机是什么？**
7. **GRPO（Group Relative Policy Optimization）与 PPO 的区别在哪里？为什么 GRPO 不需要 Critic Model？**
8. **DeepSeek-V3 的 671B MoE（256 experts / 37B active）对比 Mixtral 的 8x7B（8 experts / 13B active），在专家数量、路由策略、负载均衡上前者为何能显著超越？**
9. **DeepSeek 系列从 Dense（7B/67B）到 MoE（236B → 671B），训练成本从 $? 降到 ~$5.5M（V3）。具体是哪些技术创新带来了成本的大幅下降？**
10. **DeepSeek-V4 如何将 V3 的高效架构与 R1 的推理能力深度融合？双模式（思考/非思考）在单一模型中的实现挑战是什么？**
11. **R1 蒸馏为什么能将推理能力迁移到小模型（如 32B 超越 o1-mini）？蒸馏小模型 vs 原生 RL 训练小模型在推理能力上有什么本质差异？**
