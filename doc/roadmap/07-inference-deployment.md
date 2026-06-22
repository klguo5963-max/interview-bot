# 推理部署演进技术路线图

> 从 "能跑就行" 到 "又快又省"：大模型推理部署的优化演进路径。
> 核心矛盾：**模型能力（参数量）与部署代价（显存/延迟/吞吐）之间的剪刀差。**

```
时间线概览（2018-2024）：

FP32推理 ──────────┬── 2018 原始 Transformer，算力换效果，无优化
                  │
量化 (PTQ) ────────┼── 2019 GPU Tensor Core 支持 INT8，推理成本首次下降
                  │
量化 (QAT) ────────┼── 2020 精度恢复，但需要训练流程介入
                  │
知识蒸馏 ──────────┼── 2019-2020 DistilBERT/TinyBERT，Teacher→Student
                  │
模型剪枝 ──────────┼── 2020 结构化/非结构化剪枝，SparseGPT (2023)
                  │
FlashAttention ────┼── 2022 IO-aware 算子优化，O(n²)→近似线性
                  │
vLLM/PagedAttn ────┼── 2023 KV Cache 显存管理革命，Continuous Batching
                  │
推理优化全景 ──────┼── 2024 算子+显存+模型压缩+系统调度四层协同
```

为什么要压缩模型？
- GPT-3 175B 在 FP16 下需要 **350GB 显存**
- 一张 A100-80G 只能放 1/4 个模型
- 推理延迟：175B 参数每 token 需 175B 次浮点运算
- 部署成本直接决定产品可行性

---

## 目录

1. [原生 FP32 推理（2018）](#原生-fp32-推理2018)
2. [量化 — PTQ 后训练量化（2019-2020）](#量化--ptq-后训练量化2019-2020)
3. [量化 — QAT 量化感知训练（2020-2021）](#量化--qat-量化感知训练2020-2021)
4. [知识蒸馏（2019-2020）](#知识蒸馏2019-2020)
5. [模型剪枝（2020-2023）](#模型剪枝2020-2023)
6. [FlashAttention（2022）](#flashattention2022)
7. [vLLM / PagedAttention（2023）](#vllm--pagedattention2023)
8. [推理优化全景图](#推理优化全景图)
9. [面试高频题汇总](#面试高频题汇总)

---

## 原生 FP32 推理（2018）

**背景/解决了什么问题：**

原始 Transformer 和 BERT/GPT 系列使用 FP32（单精度浮点，32-bit）进行推理。这是最早期的方案，核心目标只是"让模型能跑"，没有任何推理优化。

问题是显而易见的：
- 1 个 FP32 参数 = 4 字节
- GPT-3 175B 参数 → 175B × 4B = **700GB 显存**
- 一张 A100-80G 连 1/8 都放不下
- 推理延迟 = 每 token 175B × 2 FLOPs ≈ 350 GFLOPs 计算量

**核心思想（一句话）：**

不做任何优化，用原始精度直接前向传播，以最高计算资源消耗换取最容易实现的推理流程。

**架构要点：**

1. **标准矩阵乘法**：`A(m×k) × B(k×n)` 使用 FP32 累加器，不做任何精度折损
2. **逐层前向传播**：每层的输入/权重/输出均为 FP32
3. **无算子融合**：每个操作（MatMul → Add → LayerNorm → GELU → MatMul）都是独立 kernel 调用
4. **无显存优化**：整批输入一次性加载，中间激活值全部保留

```
输入 X (FP32) → Linear(FP32) → LayerNorm(FP32) → GELU(FP32) → ...
                    ↓
            权重 W (FP32) — 4B 每参数
```

**对比分析：**

| 维度 | FP32推理 | 前代（无） | 同期替代（FP16混合精度） |
|------|---------|-----------|-----------------------|
| 参数量上限 | 20B 以下才可单卡部署 | — | ~40B 单卡 A100-80G |
| 存储需求 | 4B/参数 | — | 2B/参数 |
| 计算延迟 | 基准（最慢） | — | ~2x 加速（Tensor Core） |
| 精度 | 无损 | — | 可接受（极少退化） |
| 部署成本 | 极高 | — | 减半 |
| 开发复杂度 | 最低 | — | 低（AMP 自动混合精度） |

**带来的新问题：**

1. **成本爆炸**：部署 GPT-3 175B 需要 8+ 张 A100，单次推理成本极高
2. **显存瓶颈**：模型放不下→模型并行→通信开销→延迟飙升
3. **功耗问题**：FP32 计算的能耗比 FP16 高 2-4 倍
4. **吞吐量低**：同成本下能服务的并发请求极少

**演进去向：**

→ **FP16 混合精度推理**（Tensor Core 加速，显存减半，精度几乎无损）
→ **量化（INT8/INT4）**（进一步降低存储和计算成本）
→ **算子融合与 kernel 优化**（减少 kernel launch 开销）

**面试要点：**

- 计算 GPT-3 175B 在 FP32/FP16/INT8 下各需多少显存（700GB/350GB/87.5GB）
- 什么是 FLOPs？175B 推理一次 forward 需要多少 FLOPs？
- FP32 vs FP16 vs BF16 的区别和适用范围
- 为什么 FP16 在推理任务中精度损失可接受？（推理不涉及反向传播误差累积）

---

## 量化 — PTQ 后训练量化（2019-2020）

**背景/解决了什么问题：**

FP16 只能将单参数存储从 4B 降到 2B，对大模型来说仍然不够。量化（Quantization）将权重从浮点数映射到更低比特的整数（INT8/INT4），进一步减少显存占用并利用整数计算加速。

**核心思想（一句话）：**

训练完成后，将 FP32/FP16 的权重通过缩放因子映射到 INT8/INT4 整数表示，推理时用整数矩阵乘法替代浮点矩阵乘法。

**量化原理：**

```
FP32 范围:  [-3.4e38, 3.4e38]
INT8 范围:  [-128, 127]（对称）或 [0, 255]（非对称）

映射公式（对称量化）:
  x_int = clamp(round(x_float / scale), -128, 127)
  scale = max(|x_float|) / 127

反量化:
  x_float ≈ x_int × scale
```

**架构要点：**

1. **量化类型**

| 类型 | 公式 | 特点 |
|------|------|------|
| **对称量化** | `x_int = clamp(round(x / scale))` | scale 由最大值决定；适合权重（对称分布） |
| **非对称量化** | `x_int = clamp(round((x - zero_point) / scale))` | 多一个 zero_point；适合激活值（ReLU 后非负） |

2. **量化粒度**

| 粒度 | 每个 scale 覆盖范围 | 精度 | 计算开销 |
|------|-------------------|------|---------|
| **per-tensor** | 整个张量共享一个 scale | 低 | 最低 |
| **per-channel** | 每个输出通道一个 scale | 中 | 低 |
| **per-group** | 每 N 个元素一组一个 scale | 高 | 中（GPTQ） |
| **per-element** | 每个元素一个 scale | 最高 | 极高（少见） |

3. **校准过程（Calibration）**

```
训练后模型 → 输入校准数据集（几百条） → 收集激活值统计分布 → 计算 scale/zero_point → 量化权重
```

**对比分析：**

| 维度 | PTQ | 前代（FP16） | QAT（同期更优方案） |
|------|-----|-------------|-------------------|
| 精度损失 | INT8 约 0.5-1%，INT4 约 2-5% | 无损 | INT4 约 <1% |
| 所需数据 | 几百条校准数据 | 无需 | 完整训练数据 |
| 计算成本 | 小时级别 | 无需 | 天级别（重新训练） |
| 部署流程 | 直接量化 | 直接加载 | 重训+量化 |
| 适用模型 | 所有 | 所有 | 需访问训练流程 |

**带来的新问题：**

1. **精度退化**：INT4 量化后低比特退化明显，特别是小模型或 outlier channel 较多的层
2. **Outlier 问题**：LLM 激活值中存在大量 outlier（某些 channel 的值比其他大 10-100 倍），导致量化误差放大
3. **校准集选择**：校准数据分布与真实推理分布不匹配时效果变差
4. **硬件支持**：INT4 矩阵乘法需要特定硬件（Ampere+ GPU 的 INT4 Tensor Core）

**演进去向：**

→ **GPTQ（2022）**：基于 Optimal Brain Quantization 的 4-bit 量化，用 Hessian 矩阵指导量化
→ **AWQ（2023）**：激活值感知量化，保护 outlier channel
→ **GGUF / llama.cpp**：CPU 友好的量化格式（Q4_0, Q4_K_M, Q5_K_M 等），K-Quant 分组成组量化
→ **QAT**：如果 PTQ 精度不够，回到训练流程做量化感知训练

**面试要点：**

- 手写对称/非对称量化的 scale 和 zero_point 计算方法
- 对称 vs 非对称量化的适用场景（权重用对称，ReLU 后激活用非对称）
- per-tensor vs per-channel vs per-group 量化各有什么优劣
- 什么是量化误差？如何量化估计？（量化后浮点值与原始值的差异）
- GPT-3 175B 在 INT8 下需要多少显存？→ 175B × 1B = 175GB（权重）+ KV Cache + 激活 ≈ 200GB+
- 大模型量化中的 outlier channel 问题是什么？如何解决？

---

## 量化 — QAT 量化感知训练（2020-2021）

**背景/解决了什么问题：**

PTQ 在校准数据有限时精度损失较大，特别是 INT4 量化。如果能在训练过程中就让模型"习惯"量化带来的误差，量化后的精度可以显著提升。

**核心思想（一句话）：**

在训练/微调过程中模拟量化操作（Fake Quantization），让模型参数学会适应量化噪声，推理时再替换为真正的量化算子。

**架构要点：**

1. **Fake Quantization 节点**：在训练图中插入 Quantize/Dequantize 操作

```
训练时:  W_fp32 → [FakeQuant] → W_quant_sim → MatMul(X_fp32, W_quant_sim)
              ↓
        实际存储仍为 FP32，但前向传播模拟了量化误差

推理时:  W_fp32 → [RealQuant] → W_int8 → MatMul(X_int8, W_int8)
```

2. **直通估计器（STE, Straight-Through Estimator）**

```
量化操作的梯度几乎处处为 0（round 函数的导数除外）。
STE 绕过量化节点的梯度：前向传播用量化值，反向传播时假装量化不存在，梯度直接通过。
```

3. **训练流程**

```
预训练模型 → 插入 FakeQuant 节点 → 在训练数据上继续训练若干 epoch → 冻结 scale/zero_point → 导出 INT8/INT4 模型
```

**对比分析：**

| 维度 | QAT | PTQ | 两者对比 |
|------|-----|-----|---------|
| 精度（INT4） | 接近 FP16（<1% loss） | 2-5% loss | QAT 明显更优 |
| 训练成本 | 需要完整训练流程（天级） | 仅需校准（小时级） | PTQ 便宜 10-100x |
| 数据需求 | 完整训练集 | 几百条校准数据 | PTQ 数据需求低 |
| 流程复杂度 | 高（改训练代码 + 部署流程） | 低（Post-hoc） | PTQ 更简单 |
| 维护成本 | 模型迭代需重新 QAT | 直接量化新模型 | PTQ 维护成本低 |

**带来的新问题：**

1. **训练流程绑定**：需要访问原始训练 pipeline，对第三方模型（如 GPT-4 API）不可用
2. **训练成本**：大模型 QAT 仍需大量 GPU 算力（LLaMA-65B QAT 需要数百 GPU-hours）
3. **量化算子依赖**：训练时模拟量化和推理时真正量化算子之间可能存在行为差异
4. **跨硬件迁移问题**：不同硬件的 INT8/INT4 计算语义不同，QAT 需针对特定硬件

**演进去向：**

→ **LLM-QAT（2023）**：用预训练模型自己生成数据做 QAT，无需原始训练数据
→ **QLoRA（2023）**：在 LoRA 微调中做 NF4 量化，首次在消费级 GPU 上微调 65B 模型
→ **AQLM（2024）**：Additive Quantization，将权重分解为多个码本之和，提高低位宽量化精度

**面试要点：**

- QAT 的核心：Fake Quantization + STE（直通估计器）原理
- 为什么需要 STE？round() 函数的梯度问题
- PTQ vs QAT 的选型决策：什么时候必须上 QAT？（INT4 且精度敏感场景）
- QLoRA 的双重量化（Double Quantization）和 NF4 数据类型
- LLM-QAT 的训练数据生成策略

---

## 知识蒸馏（2019-2020）

**背景/解决了什么问题：**

大模型部署成本极高，但小模型从头训练效果往往远不如大模型。知识蒸馏（Knowledge Distillation, KD）试图将大模型（Teacher）的"知识"迁移到小模型（Student），让小模型在更小的参数量下逼近大模型的能力。

**核心思想（一句话）：**

使用大模型的输出分布（soft labels）作为训练目标来指导小模型训练，让小模型学习大模型的"决策边界"而非仅学习硬标签。

**架构要点：**

1. **蒸馏损失函数**

```
L_total = α × L_CE(student_logits, hard_labels) + β × L_KL(student_logits, teacher_logits)

其中：
- L_CE: 标准交叉熵（学习真实标签）
- L_KL: KL 散度（学习 Teacher 的软标签分布）
- α, β: 平衡系数
- teacher_logits: Teacher 模型（大模型）的输出 logits（经温度 T 软化）

Softmax with Temperature:
  p_i = exp(z_i / T) / Σ exp(z_j / T)
  T 越大 → 分布越平滑，类别间相对关系越清晰
```

2. **蒸馏范式**

| 范式 | 方式 | 代表 |
|------|------|------|
| **Logit 蒸馏** | Student 模仿 Teacher 的 logits 分布 | DistilBERT |
| **特征蒸馏** | Student 模仿 Teacher 中间层特征 | TinyBERT, MobileBERT |
| **关系蒸馏** | Student 模仿 Teacher 的层间/样本间关系 | PKD |
| **自蒸馏** | 模型自己教自己（Deep & Thin 结构） | Born-Again Networks |

3. **典型流程（DistilBERT）**

```
BERT-base (110M) → Teacher
↓ 初始化 Student（取一半的层）
DistilBERT (66M) → Student
↓ 在预训练数据上用 KD 训练
Student 保留 97% 的 BERT 能力，体积减少 40%，速度提升 60%
```

**对比分析：**

| 维度 | 知识蒸馏 | 量化 | 剪枝 |
|------|---------|------|------|
| 原理 | 改变参数值 | 降低参数精度 | 减少参数数量 |
| 参数量 | 减少（Student 更小） | 不变 | 减少 |
| 精度保留 | 高（97%+） | 高（INT8） | 中等 |
| 训练成本 | 高（需训练 Student） | 低（PTQ）或高（QAT） | 低到高 |
| 部署加速 | 大（2x+ 参数少） | 中（1.5-2x 计算加速） | 中（视稀疏度） |
| 独立使用 | 需 Teacher | 不需要 | 不需要 |

**带来的新问题：**

1. **Teacher-Student 能力差距**：Teacher 和 Student 架构差异大时蒸馏效果下降
2. **训练成本**：需要运行 Teacher 推理生成 soft labels，大模型 Teacher 本身成本很高
3. **知识容量限制**：Student 的架构容量上限决定了它能学到多少知识
4. **任务特异性**：蒸馏通常针对特定任务，通用蒸馏效果差
5. **Teacher 噪声传播**：Teacher 的错误判断会被 Student 继承

**演进去向：**

→ **DistilBERT / TinyBERT / MobileBERT**：BERT 系列的经典蒸馏方案
→ **MiniLLM（2023）**：生成式语言模型的蒸馏，解决序列级 KL 散度优化
→ **蒸馏 + 量化 + 剪枝 混合使用**：先蒸馏减小模型，再量化降低精度，再剪枝去除冗余参数
→ **渐进式蒸馏**：多阶段逐步缩小 Student 架构

**面试要点：**

- 蒸馏的三要素：Teacher、Student、蒸馏损失函数（温度 T 的作用）
- 为什么使用软标签（soft labels）而非硬标签（hard labels）？软标签包含了类别间的关系信息
- 温度 T 的作用机理：T 越大，softmax 分布越平滑，保留更多"次优类别"的信息
- DistilBERT 相比 BERT-base 的具体改进：层数减半、动态掩码、余弦学习率
- 蒸馏 + 量化 + 剪枝能否叠加使用？效果叠加但收益递减

---

## 模型剪枝（2020-2023）

**背景/解决了什么问题：**

大模型参数存在大量冗余（部分权重对最终输出几乎没有贡献）。剪枝（Pruning）通过移除冗余参数来减小模型体积，在轻微精度损失下实现加速。

**核心思想（一句话）：**

根据某种重要性指标识别并移除模型中不重要的参数或结构，在保持模型能力的前提下减少计算量和存储量。

**架构要点：**

1. **剪枝粒度**

| 类型 | 粒度 | 剪枝单位 | 硬件效率 | 代表方法 |
|------|------|---------|---------|---------|
| **非结构化剪枝** | 单个权重 | 单个参数 | 低（稀疏矩阵加速有限） | Magnitude Pruning |
| **结构化剪枝** | 整个通道/注意力头/层 | 连续参数块 | 高（直接减少 FLOPs） | SparseGPT |
| **半结构化剪枝（N:M）** | 每 M 个中保留 N 个 | 固定模式 | 高（NVIDIA 2:4 Sparse Tensor Core） | 2:4 Sparsity |

2. **重要性评估方法**

```
Magnitude（幅度）：|W_ij| 越小越不重要 → 最简单也最常用
Gradient（梯度）：∇L 越大越重要 → 考虑了对损失的影响
Hessian（二阶）：H_ii 越大越重要 → Optimal Brain Surgeon
SNIP：连接对损失的影响（通过掩码梯度）
```

3. **SparseGPT（2023）**

```
核心思路：对每一行权重做最优稀疏化
输入：权重矩阵 W，数据校准集 X
流程：
  1. 对每一行，用 Hessian 矩阵估计移除每个权重的影响
  2. 选择要剪枝的权重（基于影响估计）
  3. 用最小二乘法调整剩余权重以补偿被剪枝的权重
  4. 逐行/逐列迭代，直到达到目标稀疏度

特点：
  - 无需训练，一次 forward 即可完成
  - 可在 50% 稀疏度下保持原模型精度
  - 适用于任意 Transformer 架构
```

**对比分析：**

| 维度 | 剪枝 | 量化 | 蒸馏 |
|------|------|------|------|
| 减少什么 | 参数数量 | 参数位宽 | 参数总量（Student 更小） |
| 加速原理 | 减少 FLOPs | INT 计算更快 | 架构更小 |
| 硬件支持 | 稀疏加速器（e.g., A100 2:4） | Tensor Core | 标准硬件 |
| 精度-压缩比 | 50% 稀疏→无损，90% +→大掉点 | INT4→2-5% loss | 取决于 Student 大小 |
| 组合性 | 可与量化叠加 | 可与剪枝叠加 | 可与量化/剪枝叠加 |

**带来的新问题：**

1. **硬件加速受限**：非结构化剪枝产生的稀疏矩阵缺少专用硬件加速，实际加速不如理论值
2. **稀疏训练困难**：Dynamic sparsity 训练不稳定，剪枝位置在训练中动态变化
3. **精度-稀疏度 tradeoff**：高稀疏度（>80%）下精度断崖式下降
4. **架构依赖**：不同架构对剪枝的敏感度差异大（Transformer 比 CNN 更敏感）
5. **重要性评估误差**：一阶/二阶方法的近似误差在大模型上会放大

**演进去向：**

→ **NVIDIA 2:4 Fine-grained Structured Sparsity**：硬件原生支持的半结构化剪枝模式
→ **Pruning + Quantization 联合优化**：在不同层使用不同的稀疏度和量化位宽
→ **Layer Drop**：运行时动态跳过不重要的层（Deja Vu / Fast Transformer Decoding）
→ **Mixture of Experts（MoE）**：激活部分参数，间接实现"稀疏化"

**面试要点：**

- 结构化 vs 非结构化剪枝的优缺点和适用场景
- SparseGPT 为什么能做到无需训练即可剪枝？（用最优补偿修复剪枝误差）
- 2:4 Sparsity 在 A100 上能带来多少加速？（2x 理论，实际约 1.3-1.7x）
- 剪枝和量化的叠加效果如何计算？（参数减少 50% + 位宽减半 = 体积减少 75%）
- 大模型剪枝后为什么需要 fine-tune 恢复精度？

---

## FlashAttention（2022）

**背景/解决了什么问题：**

Transformer 的自注意力（Self-Attention）计算复杂度为 O(n²d)，其中 n 是序列长度，d 是隐层维度。注意力计算中的矩阵乘法操作频繁在 HBM（高带宽显存）和 SRAM（片上缓存）之间搬运数据，**内存带宽成为瓶颈**，计算单元大部分时间在等待数据。

对于长序列（如 8K/32K/128K tokens），注意力计算和显存占用都呈平方级增长，导致大模型无法处理长上下文。

**核心思想（一句话）：**

通过 **IO-aware（IO 感知）** 的 tiling 策略，将注意力计算分解为在 SRAM 上完成的小块计算，消除对 HBM 的中间结果读写，使计算速度受限于计算能力而非内存带宽。

**架构要点：**

1. **标准 Attention 的内存瓶颈**

```
Standard Attention:
  Q × K^T → S (n×n) → softmax(S) → P (n×n) → P × V → O (n×n)
     ↑          ↑           ↑            ↑         ↑
     HBM        HBM         HBM          HBM       HBM
  读 Q,K     写 S      读 S,写 P    读 P,V   写 O

瓶颈：S 和 P 这两张 n×n 的大矩阵需要完整的显存读写
对于 n=4096, d=128:
  S 的大小 = 4096 × 4096 × 2B ≈ 32MB → 仅一次读写就需 64MB HBM 带宽
  而 SRAM 通常只有 192KB（A100），远放不下
```

2. **FlashAttention 算法概览**

```
核心思想：Tiling（分块）+ Recomputation（重计算）

步骤：
  1. 将 Q, K, V 切分为小块 (blocks)，每个块适合 SRAM 大小
  2. 对于每一对 Q-block 和 K-block：
     a. 从 HBM 加载到 SRAM（一次性读取，多步使用）
     b. 在 SRAM 上计算 S_block = Q_block × K_block^T
     c. 在 SRAM 上计算 softmax(S_block)（使用在线 softmax 算法）
     d. 在 SRAM 上累加 P_block × V_block
  3. 最终结果写回 HBM

关键创新——Online Softmax：
  - 不能在不知道全局最大值的情况下计算 softmax
  - FlashAttention 使用两阶段法：先计算局部 softmax，再合并全局结果
  - 每个 block 独立计算，最后做 rescale 合并
```

3. **FlashAttention-2（2023）优化**

```
改进点：
  - 减少非矩阵计算操作（softmax 的分摊因子计算优化）
  - 降低 warp-level 同步开销
  - 更好的 work partitioning：Q-block 在 thread-block 间分配
  - 相比 FlashAttention v1 加速约 2x
```

**对比分析：**

| 维度 | FlashAttention | 标准 Attention | 同期替代（Sparse Attention） |
|------|---------------|---------------|--------------------------|
| 时间复杂度 | O(n²d) | O(n²d) | O(n√n) 或 O(n log n) |
| IO 复杂度 | O(n²d²/M)（M=SRAM尺寸） | O(n²d + n²) | 低于标准 |
| 实际加速（n=4K） | 2-4x | 1x | 1.5-2x |
| 精度 | 完全等价（数学等价） | 基准 | 有近似误差 |
| 长序列支持（32K+） | 可行（显存 O(n)） | HBM OOM | 可行但有精度损失 |
| 实现复杂度 | 高（CUDA kernel 编写） | 低（PyTorch 内置） | 中 |

**带来的新问题：**

1. **CUDA kernel 复杂度**：手写 FlashAttention 的 GPU kernel 非常复杂，社区依赖 cuDNN / PyTorch 集成
2. **短序列优势不明显**：序列长度 < 512 时，标准 Attention 的 IO 开销不显著，FlashAttention 优势有限
3. **Online Softmax 的数值稳定性**：大规模 tiling 时 rescale 累积可能导致精度微妙变化
4. **Transformer 架构限制**：只优化了 Attention 部分，FFN 层的 IO 瓶颈仍需单独优化

**演进去向：**

→ **FlashAttention-3（2024）**：利用 Hopper GPU 的 WGMMA 指令和异步分片进一步加速
→ **Ring Attention / Blockwise Attention**：分布到多个 GPU 上处理更长的序列
→ **Multi-Query Attention（MQA） / Grouped-Query Attention（GQA）**：减少 KV head 数，降低 KV Cache 大小 + 提升 Attention 计算效率
→ **DeepSeek-V2 的 Multi-head Latent Attention（MLA）**：对 KV 进行低秩压缩，进一步减少显存和计算

**面试要点：**

- 标准 Attention 的计算复杂度和 IO 复杂度公式推导
- FlashAttention 为什么是 IO-aware 而非 compute-aware？
- Tiling 策略中的"在线 softmax"如何工作？（在线归一化的数学原理）
- FlashAttention 相比标准 Attention 精度是否等价？为什么？
- A100 的 SRAM/HBM 带宽差异有多大？（SRAM ~19TB/s vs HBM ~2TB/s，~10x 差距）
- FlashAttention-1 和 2 的核心区别是什么？

---

## vLLM / PagedAttention（2023）

**背景/解决了什么问题：**

大模型推理的 Decoding 阶段（逐 token 生成），每生成一个 token 就需要读取全部 KV Cache（Key-Value缓存）。KV Cache 存在三个严重问题：

1. **显存碎片化**：KV Cache 动态增长（每个请求的序列长度未知），传统的显存分配方式（预分配或按需分配）导致大量碎片和浪费
2. **显存浪费**：预分配最大长度的 KV Cache 导致约 **60-80%** 的显存被浪费（因为输出通常远小于 max_tokens）
3. **批处理受限**：由于显存浪费，单个 batch 能容纳的请求数远少于理论值，吞吐量受限

具体数据：
- LLaMA-13B：每个 token 的 KV Cache 约 800KB（40层 × 2 × 4096维 × 2B）
- 4096 序列长度 → 约 3.2GB
- 若预分配 4096 但实际输出 256 token → 浪费 ~90%

**核心思想（一句话）：**

借鉴操作系统 **虚拟内存分页（Paging）** 的思想，将 KV Cache 切分为固定大小的 block（Page），按需分配和映射，彻底消除显存碎片和预分配浪费。

**架构要点：**

1. **基本概念**

```
物理块（Physical Block）：显存上固定大小的连续区域（比如 16 token 的 KV）
逻辑块（Logical Block）：请求的虚拟地址空间，按需映射到物理块
块表（Block Table）：逻辑到物理的映射表（类似 OS 的页表）
```

2. **工作机制**

```
初始化：请求到来时，分配一个逻辑块序列，但不分配物理块
生成过程：
  Step 1: 生成第一个 token → 分配物理块 A，逻辑块0 → 物理块A
  Step 2: 生成第 2-16 个 token → 写入物理块 A（同一 block）
  Step 3: 生成第 17 个 token → 分配物理块 B，逻辑块1 → 物理块B
  ...
  
多请求批处理：
  每个请求维护自己的逻辑-物理映射
  不同请求的显存空间在物理上交错分布（非连续）
  调度器根据请求优先级动态分配/回收物理块
```

3. **共享机制（Copy-on-Write）**

```
Beam Search / Parallel Sampling:
  多个请求共享前缀的 KV Cache（例如，同一个 prompt）
  → 共享物理块，写时复制
  → 显存节省显著（共享前缀越长，节省越多）

实现：
  块表支持多对一映射
  修改时发生 copy-on-write
```

4. **核心调度策略**

```
Continuous Batching（持续批处理）：
  - 不等待整个 batch 完成再调度
  - 任一请求完成后立即将释放的物理块分配给排队的请求
  - 动态调整 batch 大小，最大程度利用显存

调度事件：
  - 请求完成 → 回收物理块 → 调度新请求
  - 请求生成新 token → 分配新物理块（如当前 block 已满）
```

**对比分析：**

| 维度 | vLLM / PagedAttention | 前代（HuggingFace Transformers） | 同期替代（FasterTransformer, TensorRT-LLM） |
|------|----------------------|--------------------------------|------------------------------------------|
| 显存利用率 | 接近 100%（按需分配） | 20-40%（预分配浪费+碎片） | 60-80%（手动优化，无分页） |
| 批处理吞吐量 | 极高（2-4x 提升） | 低 | 中到高 |
| 长序列支持 | 好（显存不浪费） | 差（OOM 率高） | 中 |
| 共享前缀优化 | 原生支持（Copy-on-Write） | 不支持 | 部分支持 |
| 调度策略 | Continuous Batching | Static Batching | 部分 Continuous Batching |
| 实现复杂度 | 高（KV Cache 管理器 + 调度器） | 低 | 中 |

**带来的新问题：**

1. **块大小选择**：块大小过小→块表膨胀，过大→内部碎片（类似 OS 内部碎片）
2. **调度器开销**：动态调度增加少量延迟（通常 <5%）
3. **Attention 计算复杂度**：PagedAttention 需要在非连续物理块上做 Attention，需要特殊 kernel 支持
4. **前缀共享的淘汰策略**：多请求共享前缀的退出时机和释放策略

**演进去向：**

→ **PagedAttention 在 TensorRT-LLM / vLLM 中的集成**：成为工业标准
→ **Chunked Prefill / SplitFuse（2024）**：将 Prefill 阶段也分块，消除 Prefill vs Decode 阶段的调度矛盾
→ **S3 Cache（2024）**：高效的语义缓存共享机制，跨 session 复用 KV Cache
→ **Mooncake / DistServe（2024）**：Prefill 和 Decode 分离到不同 GPU，消除两阶段的资源竞争

**面试要点：**

- vLLM 的核心创新是什么？（借鉴 OS 虚拟内存的 PagedAttention）
- PagedAttention 解决什么具体问题？显存碎片和浪费的量化计算
- Continuous Batching 和 Static Batching 的区别和优势
- 显存利用率从 20-40% 提升到接近 100%，对吞吐量有多大影响？
- Copy-on-Write 在 Beam Search 中如何工作？
- vLLM 相比 HuggingFace generate() 的吞吐量提升具体数据（2-4x）

---

## 推理优化全景图

### 四层优化体系

```
┌─────────────────────────────────────────────────────────┐
│                     推理部署优化                          │
├──────────┬──────────────┬──────────────┬────────────────┤
│  算子层  │   显存层     │  模型压缩层  │   系统调度层    │
├──────────┼──────────────┼──────────────┼────────────────┤
│FlashAttn │ PagedAttention│ 量化(INT8/4)│ Continuous     │
│Fused Kernel│ KV Cache    │ 蒸馏        │ Batching       │
│GQA / MQA │ 优化         │ 剪枝        │ Prefill/Decode │
│Triton    │ Prefix Cache │ SparseGPT   │ 分离           │
│ 自定义CUDA│ MoE 专家路由 │ QLoRA/AWQ   │ Chunked Prefill│
├──────────┼──────────────┼──────────────┼────────────────┤
│  计算加速 │  显存管理    │  模型瘦身    │  并发调度      │
└──────────┴──────────────┴──────────────┴────────────────┘
```

### 各技术的关系

```
不是替代关系，而是叠加关系。

同一个系统可以同时使用：
  ✓ FlashAttention（算子加速）
  ✓ PagedAttention（显存管理）
  ✓ INT4 量化（模型压缩）
  ✓ Continuous Batching（系统调度）

叠加效果：
  量化 (2x 存储) × Continuous Batching (3x 吞吐) × FlashAttention (2x 延迟) ≈ 12x 综合提升
```

### 技术选型决策树

```
部署成本敏感？
├── 是 → 量化 INT4（最大体积收益）
│       精度不够？→ QAT / 蒸馏 + 量化
│
├── 延迟敏感？
│   └── FlashAttention（算子加速）+ 量化（计算加速）
│
├── 吞吐量敏感？
│   └── Continuous Batching（vLLM）+ PagedAttention
│
└── 长序列场景？
    └── FlashAttention + PagedAttention + GQA/MQA
```

### 典型部署方案对比

| 方案 | 模型大小 | 延迟 | 吞吐 | 开发成本 | 代表技术 |
|------|---------|------|------|---------|---------|
| HuggingFace Transformers | 7B | 高 | 低 | 极低 | 无优化 |
| llama.cpp | 7B-70B | 中 | 中 | 低 | GGUF 量化，CPU 推理 |
| vLLM | 7B-70B | 低 | 极高 | 中 | PagedAttn + Continuous Batching |
| TensorRT-LLM | 7B-70B | 极低 | 极高 | 高 | 算子融合 + INT4 + inflight batching |
| SGLang | 7B-70B | 低 | 极高 | 中 | RadixAttention + Structured Generation |

---

## 面试高频题汇总

### 基础理解

1. **部署大模型的核心矛盾是什么？**
   - 模型能力与部署成本的剪刀差
   - 175B 模型 FP32 需要 700GB，FP16 需要 350GB，INT8 需要 175GB，单卡 A100 仅 80GB
   - 推理优化就是要缩小这个差距

2. **模型压缩的三大路线是什么？各自的优缺点？**
   - **量化**：降低参数位宽（FP32→INT8→INT4），不动参数量
   - **蒸馏**：用 Teacher→Student 缩小模型架构
   - **剪枝**：移除冗余参数
   - 三者可叠加使用，但收益递减

3. **为什么大模型推理比训练更难优化？**
   - 推理需要使用 KV Cache（逐 token 生成，缓存膨胀）
   - Decoding 是内存瓶颈（memory-bound）而非计算瓶颈（compute-bound）
   - 请求长度动态变化（无法预分配）
   - 延迟敏感（用户在线等待，不能像训练一样 batch 到几千）

### 量化

4. **FP32, FP16, BF16, INT8, INT4 各种数据类型的表示范围和精度差异？**
   - FP32: 8-bit exp + 23-bit mantissa，范围 ±3.4e38
   - FP16: 5-bit exp + 10-bit mantissa，范围 ±65504，精度有限
   - BF16: 8-bit exp + 7-bit mantissa，范围和 FP32 相同，精度降低
   - INT8/INT4: 固定精度，通过 scale 映射到浮点范围

5. **对称量化和非对称量化的区别？各自适用场景？**
   - 对称：scale 由 |max| 决定，零点和浮点 0 对齐
   - 非对称：多一个 zero_point，能更好地匹配非对称分布
   - 权重分布通常对称→对称量化；ReLU 后激活值非负→非对称量化

6. **PTQ 和 QAT 的区别？何时选择 QAT？**
   - 精度不够时（INT4 下精度退化 > 3%）需要 QAT
   - 训练数据可用 + 有 GPU 资源做 fine-tune

7. **大模型量化的 outlier channel 是什么？为什么 INT8 能扛但 INT4 扛不住？**
   - 某些 channel 的值比其他大 10-100x，超出量化范围
   - INT8 有 256 个等级，INT4 只有 16 个等级，outlier 占用大部分量化范围

### 蒸馏

8. **知识蒸馏中温度 T 的作用是什么？T 越大/越小各有什么影响？**
   - T 越大，softmax 分布越平滑，保留类别间相对关系信息
   - T=1 退化为标准 softmax
   - T 太大 → 软标签过于平滑，信息稀释

9. **为什么 soft label 比 hard label 更有利于 Student 学习？**
   - Soft label 包含了 Teacher 的"类间相似性认知"（例如，一张猫的图片，狗的概率 > 汽车的概率）
   - 学习到了 Teacher 的决策边界，而非仅学习分类结果

### 剪枝

10. **结构化剪枝和非结构化剪枝的区别？哪一种是实际部署中更实用的？**
    - 非结构化：任意位置剪枝，稀疏矩阵，硬件加速有限
    - 结构化：按通道/头/层剪枝，直接减少 FLOPs
    - 实际部署更倾向结构化或 N:M 半结构化（有硬件加速）

11. **SparseGPT 的原理？为什么能做到无需重新训练？**
    - 用 Hessian 矩阵估计每个权重的重要性
    - 移除权重后用最小二乘法补偿剩余权重
    - 一次 forward 即可完成，无需梯度回传

### FlashAttention

12. **标准 Attention 的计算瓶颈是什么？FlashAttention 如何解决？**
    - 瓶颈是 HBM 带宽（IO-bound），不是计算
    - Tiling：在 SRAM 上分块计算，减少 HBM 读写
    - Online Softmax：无需完整 n×n 矩阵即可计算

13. **FlashAttention 和标准 Attention 的精度是否完全一致？**
    - 数学上完全等价（只是改变了计算顺序和位置）
    - 但由于浮点累加顺序不同，可能会有微小的数值差异（通常可忽略）

### vLLM / PagedAttention

14. **PagedAttention 解决了什么具体问题？为什么之前没有人这样做？**
    - 显存碎片和预分配浪费（60-80% 浪费）
    - 将 OS 的虚拟内存思想引入推理引擎
    - 之前是"应用层思维"（预分配数组），缺少"系统层思维"（分页管理）

15. **Continuous Batching 的调度策略是什么？比 Static Batching 好在哪？**
    - Static Batching：等整个 batch 完成再调度新请求
    - Continuous Batching：任一请求完成立即回收并调度新请求
    - 好处：显存利用率高，响应延迟低，吞吐量提升 2-4x

16. **vLLM 的 Copy-on-Write 在什么场景下生效？**
    - Beam Search 或 Parallel Sampling 时共享前缀 KV Cache
    - 多个请求共用相同 prompt 的 KV Cache

### 综合

17. **假设你要部署一个 70B 模型，单卡 A100-80G，最多能部署多大 batch size？**
    - 模型权重（INT4）：70B × 0.5B = 35GB
    - 模型权重（INT8）：70B × 1B = 70GB → 单卡放不下
    - KV Cache（假设 2048 序列，16 batch）：约 10GB
    - 激活值 + 其他开销：约 5GB
    - 可用：35+10+5=50GB < 80GB → INT4 单卡可部署

18. **你会在哪些场景下选择使用 TensorRT-LLM 而非 vLLM？**
    - 需要极致低延迟（生产级）
    - 使用 NVIDIA GPU（TensorRT 深度绑定）
    - 有工程团队维护复杂的 kernel 编译流程
    - vLLM 更适合快速部署和实验

19. **推理优化中，为什么"KV Cache 优化"是最重要的一环？**
    - 对长序列，KV Cache 可占 50%+ 的总显存
    - 动态增长的特性使其成为批处理瓶颈
    - Decoding 阶段每次都要读取全部 KV Cache，是主要的内存带宽消耗者

---

> **一句话总结演进脉络：**
> 从"跑得动就行"（FP32 无优化），到"削足适履"（量化/蒸馏/剪枝把模型变小），再到"更省更快"（FlashAttention 优化算子、PagedAttention 优化显存），最终到"系统性调度"（Continuous Batching 提升吞吐）。每一次演进都是对 **显存 × 延迟 × 吞吐** 三维度的新平衡。
