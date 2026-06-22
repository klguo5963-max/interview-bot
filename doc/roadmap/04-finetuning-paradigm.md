# 微调范式演进路线图

> 从 Full Fine-tuning 到 QLoRA：大模型微调的成本革命与效率进化

---

## 为什么需要 PEFT？（Parameter-Efficient Fine-Tuning）

### 全量微调的三个不可承受之重

| 维度 | 问题 | 数据 |
|------|------|------|
| **显存成本** | 全量微调需要存储：模型参数 + 优化器状态 + 梯度 + 激活值。AdamW 需要为每个参数保存 2 个动量变量。 | LLaMA-65B 全量微调约需 780 GB 显存（8 × A100 80G 集群勉强可跑） |
| **存储成本** | 每个任务/领域产生一个独立的完整模型副本 | 1000 个下游任务 = 1000 × 65B = 65TB 参数 |
| **协作成本** | 全量微调需要完整训练 pipeline，数据/算力门槛高，无法快速迭代 | 训练一次 LLaMA-65B 需要数周、数十万美元 |

### PEFT 的核心思路

> **在冻结大模型绝大部分参数的前提下，只训练极少量新增/可学习参数，在下游任务上取得接近全量微调的效果。**

关键洞察：预训练模型已经学到了通用的语言/知识表示，下游任务只需要在模型"深处"做轻量级适配——就像给一个博学的专家配一本领域词典，而不是重新培训专家本人。

---

## 演进路线图（时间线）

```
Full Fine-tune ──→ Adapter ──→ Prefix Tuning ──→ Prompt Tuning ──→ LoRA ──→ QLoRA
    (2018)         (2019)         (2021)            (2021)          (2021)      (2023)
    基准           插入小模块     前缀向量         软提示           低秩分解    量化+LoRA
```

---

### Full Fine-tune（2018）

**背景/解决了什么问题：**
BERT、GPT 等预训练模型出现后，需要一种方式将通用模型适配到具体任务。最直接的方法就是用下游任务数据对整个模型参数进行梯度更新。这是最早的微调范式，也是后续所有 PEFT 方法的性能"上限基准"。

**核心思想（一句话）：**
用下游任务数据对预训练模型的**全部参数**进行反向传播更新，让模型从"通用"变为"专用"。

**架构要点：**
- 加载预训练 checkpoint 作为初始化权重
- 在下游任务数据上做完整的 forward + backward pass
- 更新每一层所有参数（Embedding、Attention、FFN、LayerNorm、Head）
- 优化器通常使用 AdamW，需要保存 2 倍于参数量的动量项
- 学习率通常比预训练阶段小 1~2 个数量级（1e-5 ~ 5e-5）

**对比分析：**
- ✅ 理论上限最高（参数空间完全释放）
- ✅ 实现最简单（没有额外结构）
- ❌ 显存开销大（参数 + 动量 + 激活 ≈ 4~12 倍的参数量）
- ❌ 每个任务一个独立模型副本，存储成本线性增长
- ❌ 小数据集容易过拟合

**带来的新问题：**
- 模型规模从 BERT-Base（110M）增长到 GPT-3（175B），全量微调的显存/算力成本呈指数级上升
- 催生了"模型越大，越需要 PEFT"的必然趋势

**演进去向：**
Adapter（2019）—— 既然不能微调全部参数，能不能只微调插入的小模块？

**面试要点：**
- 全量微调的显存构成：参数（4 bytes × N）+ 梯度（4 bytes × N）+ 优化器状态（8 bytes × N）= 16N bytes（AdamW FP32）
- 激活值节省技巧：gradient checkpointing（用计算换显存）
- 为什么全量微调是 PEFT 的 upper bound？（参数空间更大，理论上能找到更优解）

---

### Adapter（2019）

> Houlsby et al., "Parameter-Efficient Transfer Learning for NLP", ICML 2019

**背景/解决了什么问题：**
模型越来越大（BERT-Large 340M → GPT-2 1.5B），全量微调的成本开始变得不可接受。需要一种方法，在冻结主干模型的前提下，通过**插入少量可训练模块**来适配下游任务。

**核心思想（一句话）：**
在 Transformer 每一层的 Attention 和 FFN 之后，插入一个 bottleneck 结构的 adapter 模块（降维 → 非线性 → 升维），只训练 adapter 参数。

**架构要点：**
```
原始：LayerNorm → Attention → Skip → FFN → Skip
Adapter: LayerNorm → Attention → Adapter → Skip → FFN → Adapter → Skip
                                     ↓
                          Adapter结构: Down-Proj(d→r)
                                    → 非线性激活（ReLU/GELU）
                                    → Up-Proj(r→d)
                                    → 残差连接
```
- 每个 adapter 的参数量: `d × r + r × d = 2dr`（d 是 hidden size, r 是 bottleneck size, r << d）
- 典型设置: r = 64, d = 768（BERT-Base），每个 adapter 约 98K 参数，总新增约 2%
- 每个任务只需要存 adapter 参数（几 MB），主干模型共享

**对比分析：**
| 对比维度 | Adapter | Full Fine-tune |
|---------|---------|---------------|
| 可训练参数量 | ~2-5% | 100% |
| 训练显存 | 显著降低 | 极高 |
| 推理延迟 | 增加（需要串行计算 adapter） | 无增加 |
| 任务存储 | 仅存 adapter 权重（MB级） | 完整模型（GB级） |

**带来的新问题：**
- **推理延迟**：adapter 插入在 Transformer 层内部，没有额外的并行分支，每次 forward 都需要串行计算 adapter，在大规模部署时延迟增加不可忽视
- 参数效率还不够极致（仍有 2-5% 的可训练参数）
- 需要修改模型结构，对某些推理框架不友好

**演进去向：**
Prefix Tuning（2021）—— 能否不修改模型结构，只在输入层做文章？

**面试要点：**
- bottleneck 结构为什么有效？（瓶颈强制信息压缩，类似于自动编码器的降维表示学习）
- Adapter 的残差连接为什么重要？（保证初始化时 adapter 不影响原模型输出）
- Adapter 的推理延迟 vs LoRA 的推理无延迟（关键区别）

---

### Prefix Tuning（2021）

> Li & Liang, "Prefix-Tuning: Optimizing Continuous Prompts for Generation", ACL 2021

**背景/解决了什么问题：**
Adapter 虽然参数高效，但插入新模块带来了推理延迟和模型结构修改。Prompt Engineering 显示，精心设计的离散 Prompt 可以引导大模型行为，但离散 prompt 不可微分、需要手工设计。能否将 prompt 变成**可训练的连续向量**，在不改模型结构的前提下实现任务适配？

**核心思想（一句话）：**
在 Transformer 每一层的 Key 和 Value 之前**拼接一组可训练的虚拟 token 向量（prefix）**，冻结原始模型参数，只优化这些 prefix 向量。

**架构要点：**
```
标准 Attention: Q × K^T → softmax → V
Prefix Attention: Q × [P_k; K]^T → softmax → [P_v; V]
                    ↑                    ↑
               可学习的K-prefix     可学习的V-prefix
```
- 在每一层 Transformer 的 Key 和 Value 序列前拼接 prefix 向量（长度 l）
- prefix 参数：2 × L × l × d（L = 层数, l = prefix 长度, d = hidden dim）
- prefix 的参数不依赖于输入序列长度，是固定的虚拟 token
- 训练时只更新 prefix 参数，原始参数冻结
- 推理时 prefix 参数作为 KV cache 的一部分，无额外计算开销

**对比分析：**
| 对比维度 | Prefix Tuning | Adapter |
|---------|--------------|---------|
| 修改模型结构 | 否（拼接在 attention 输入） | 是（插入新模块） |
| 推理延迟 | 几乎无增（拼接后不影响计算图） | 有增加（串行计算） |
| 可训练参数量 | ~0.1-1%（l=10~100） | ~2-5% |
| 参数随层数增长 | 线性增长（每层独立） | 线性增长（每层独立） |
| 序列长度影响 | prefix 占用有效上下文窗口 | 无影响 |

**带来的新问题：**
- prefix 占用了有效上下文窗口（特别是长 prompt 场景下，prefix 会挤占真实输入的位置）
- 初始化敏感：prefix 的初始值对收敛效果影响大（论文用真实 token 的 embedding 初始化 vs 随机初始化）
- 每层独立 prefix 导致参数量随层数线性增长，对于 70B+ 模型仍然较大

**演进去向：**
Prompt Tuning（2021）—— 既然每层都加 prefix 有些冗余，能不能只在输入 embedding 层加？

**面试要点：**
- Prefix Tuning 为什么只修改 K 和 V，不修改 Q？（直觉：prefix 作为"上下文提示"影响 attention 的 value 选择，Q 由输入决定）
- Prefix 初始化的两种方式：随机初始化 vs 真实 token embedding 初始化（后者更稳定）
- Prefix Tuning 与 In-Context Learning 的关系（都是提供额外上下文，但 prefix 是可微的）

---

### Prompt Tuning（2021）

> Lester et al., "The Power of Scale for Parameter-Efficient Prompt Tuning", EMNLP 2021

**背景/解决了什么问题：**
Prefix Tuning 需要为每一层都维护独立的 prefix 向量，参数量随层数线性增长，且占用了有效上下文窗口。Google 研究发现，**随着模型规模增大，只需在输入 embedding 层添加 soft prompt 即可达到与全量微调相当的效果**——越大的模型，PEFT 越有效。

**核心思想（一句话）：**
只在输入序列前**拼接一组可训练的 soft prompt token embedding**，冻结整个模型的所有参数，只优化这些 embedding 向量。

**架构要点：**
```
原始输入: [CLS] 今天天气怎么样 [SEP]
Prompt Tuning: [P_0] [P_1] ... [P_l] [CLS] 今天天气怎么样 [SEP]
                  ↑
           可学习的 soft prompt embedding（l 个 token）
```
- soft prompt 长度 l 通常为 5~100（论文推荐 20 左右）
- 参数量: l × d（d 为 embedding dim），与模型层数无关
- **只有输入 embedding 层有可训练参数**，transformer 层全部冻结
- 不同任务共享同一个 backbone，只需替换 soft prompt

**对比分析：**
| 对比维度 | Prompt Tuning | Prefix Tuning |
|---------|--------------|--------------|
| 可训练位置 | 仅输入 embedding 层 | 所有 Transformer 层 |
| 参数量 | l × d（固定值） | 2 × L × l × d（随层数增长） |
| 上下文占用 | 有（l 个 token 位置） | 有（l 个 token 位置） |
| 模型规模依赖性 | 强烈依赖（大模型效果好） | 不太依赖 |
| 实现复杂度 | 极低（修改 embedding 即可） | 中等（需修改 attention） |

**带来的新问题：**
- **小模型效果差**：Prompt Tuning 在小模型（<1B）上效果明显劣于全量微调，验证了"大模型才适合 PEFT"的规律
- 模型规模依赖性：需要在足够大的模型上才能逼近全量微调
- soft prompt 的可解释性差（优化出来的 embedding 不一定对应任何自然语言 token）
- 仍占用有效上下文窗口

**演进去向：**
LoRA（2021）—— 既然 prefix/prompt 都占用上下文窗口，能否在权重空间而非输入空间做适配？

**面试要点：**
- "The Power of Scale" 的核心发现：模型越大，prompt tuning 越接近 full fine-tune 的效果（大模型的参数空间更冗余，更容易通过少量扰动来适配）
- Prompt Tuning vs Prefix Tuning 的选择：模型 >10B 选 Prompt Tuning（更简单，参数更少），模型 <10B 选 Prefix Tuning（效果更好）
- Soft Prompt 初始化策略：随机 vs 词汇表采样 vs 类标签 embedding

---

### LoRA（Low-Rank Adaptation, 2021）

> Hu et al., "LoRA: Low-Rank Adaptation of Large Language Models", ICLR 2022

**背景/解决了什么问题：**
Prefix/Prompt Tuning 虽然参数高效，但占用了输入上下文窗口，且在大模型上效果才可接受。Adapter 引入了推理延迟。需要一种方法：**不增加推理延迟、不占用上下文窗口、参数量极少、且在小模型和大模型上都表现稳定。**

**核心思想（一句话）：**
预训练模型的权重更新量 ΔW 具有**低秩性（low intrinsic rank）**，可以用两个低秩矩阵 A × B 的乘积来近似表示，冻结原始 W，只优化 A 和 B。

**架构要点：**
```
原始：h = Wx
LoRA：h = Wx + BAx
          ↑     ↑
      冻结   可训练 (A: d×r, B: r×k, r << min(d,k))
```
- 通常只在 Attention 的 Q 和 V 投影矩阵上应用 LoRA（经验最优）
- Rank r 通常取 4~64
- 参数量: 2 × d × r（每层每矩阵），r=8 时约为原始参数的 0.1%~0.5%
- **推理时可将 BA 合并入 W**：W' = W + BA，推理延迟为 0
- 训练时 W 冻结，只更新 A、B，大幅度降低梯度计算量和优化器状态显存

**Intrinsic Dimension 直觉（关键洞察）：**
> 预训练模型在下游任务上的参数更新 ΔW 实际存在于一个低维子空间中。LoRA 用 r 维的低秩矩阵去近似这个 ΔW，当 r 足够大时（通常 r ≥ 4~16），可以逼近全量微调 90%+ 的效果。
>
> 类比：一个高维空间中的变化（ΔW 在 d×k 空间中），往往沿着少数几个"主方向"展开。LoRA 相当于先验地假设 ΔW 是低秩的，然后用 SVD 的思维去学习它。

**对比分析（LoRA vs 前三代 PEFT）：**
| 维度 | Adapter | Prefix Tuning | Prompt Tuning | LoRA |
|------|---------|--------------|--------------|------|
| 推理延迟 | 有（串行模块） | 极小 | 极小 | **无（可合并）** |
| 上下文占用 | 无 | 有 | 有 | **无** |
| 参数位置 | 每层插入 | 每层 K/V | 输入层 | **权重矩阵** |
| 模型独立性 | 不依赖规模 | 不依赖规模 | 依赖规模 | **不依赖规模** |
| 训练稳定性 | 稳定 | 初始化敏感 | 初始化敏感 | **稳定** |
| 实现侵入性 | 中（改结构） | 中（改 attention） | 低（改 embedding） | **低（hook 权重）** |
| 多任务部署 | 合并困难 | 切换 prompt | 切换 prompt | **热插拔（切换 BA）** |

**带来的新问题：**
- Rank r 的选择缺乏理论指导，通常靠经验（r=8~16）
- 只对 Attention 矩阵做 LoRA 可能不是最优的（FFN 和 embedding 也需要适配）
- 低秩假设不一定对所有任务成立（某些任务的 ΔW 可能是高秩的）
- LoRA 的初始化：B 初始化为 0，A 初始化为高斯分布（保证初始时 BA = 0，不干扰原模型）

**演进去向：**
QLoRA（2023）—— LoRA 已经极致参数高效了，但训练时模型权重和优化器状态的显存仍然太大。能不能把基础模型量化到 4-bit 来训练？

**面试要点：**
- LoRA 为什么推理无延迟：BA 可以合并到 W 中（W' = W + BA），推理时与原始模型计算图完全相同
- 为什么 ΔW 是低秩的？（Aghajanyan et al. 2020 的 intrinsic dimension 实验：预训练模型的解空间远小于参数空间）
- 为什么只在 Q 和 V 加 LoRA？（经验最优，论文实验表明 Q+V 的效果接近全量微调，QKVO 全加提升有限但增加开销）
- LoRA 的 scaling factor α/r 的作用（控制适配强度，α 是常数超参）
- LoRA 的秩 r 与模型大小的关系：大模型可以用更小的 r（GPT-3 175B 用 r=8 即可）

---

### QLoRA（Quantized Low-Rank Adaptation, 2023）

> Dettmers et al., "QLoRA: Efficient Finetuning of Quantized Language Models", NeurIPS 2023

**背景/解决了什么问题：**
LoRA 虽然训练参数量极少，但**基础模型仍然以 FP16/BF16 加载**，一个 65B 模型仍有 130GB+ 显存。能不能把基础模型量化到 4-bit，然后在量化模型上做 LoRA 微调？这需要解决两个核心问题：（1）4-bit 量化带来的精度损失如何在训练中弥补？（2）如何在量化权重上计算梯度？

**核心思想（一句话）：**
将预训练模型 4-bit NormalFloat 量化加载，冻结量化参数，在量化模型上应用 LoRA，通过**双重量化（Double Quantization）**和**分页优化器（Paged Optimizer）**将微调硬件门槛降到单卡 48GB（65B 模型）。

**架构要点：**
```
QLoRA = 4-bit NormalFloat Quantization + LoRA + Double Quantization + Paged Optimizers

1. NormalFloat Quantization (NF4):
   - 基于信息论最优分位数的 4-bit 量化
   - 比均匀量化（INT4）更好地保留了权重的信息量
   
2. Double Quantization:
   - 对量化常数（scale）再做一次量化（FP32→FP8）
   - 每个 weight 块原本需要一个 FP32 scale（4 bytes / block）
   - 二次量化后 scale 占用降低 50%+，平均每个参数约 0.127 额外 bit

3. Paged Optimizers:
   - 利用 CPU RAM 作为优化器状态的交换空间
   - 当 GPU 显存不足时，将暂时不需要的优化器状态分页到 CPU
   - 训练过程中自动调页，无需手动 offload
```

**显存对比（LLaMA-65B）：**
| 方案 | 模型权重 | 优化器状态 | 总显存 |
|------|---------|-----------|--------|
| Full Fine-tune FP16 | 130 GB | 260 GB | 390+ GB |
| LoRA FP16 | 130 GB | ~0.4 GB | 130+ GB |
| QLoRA NF4 | ~35 GB | ~0.4 GB | **~48 GB** |

**对比分析（LoRA vs QLoRA）：**
| 维度 | LoRA (FP16) | QLoRA (NF4) |
|------|------------|-------------|
| 基础模型精度 | FP16/BF16 (2 bytes/param) | NF4 (0.5 bytes/param) |
| 65B 模型显存 | 130 GB+ | ~48 GB |
| 单卡 A100 80G 可训练 | 7B~13B | 7B~65B |
| 效果损失 | 无 | < 1% 性能损失 |
| 训练速度 | 基准 | 略慢（需量化反量化） |
| 推理 | 合并后无延迟 | 需反量化（有延迟） |

**带来的新问题：**
- 训练速度略慢（量化/反量化的额外开销）
- 推理时 LoRA 权重合并到量化模型后，前向仍需要反量化，推理延迟高于 FP16 LoRA
- NF4 量化在某些极端值分布下信息损失不可忽略
- 双重量化增加实现复杂度

**演进去向：**
- DoRA（Weight-Decomposed Low-Rank Adaptation, 2024）：将权重分解为方向（direction）和幅度（magnitude），分别做 LoRA
- VeRA（Vector-based Random Matrix Adaptation）：用共享的随机矩阵 + 可训练缩放向量，进一步压缩参数量
- 业内趋势：模型规模继续增长（GPT-4 传闻万亿参数），4-bit/2-bit 量化 + PEFT 成为标配

**面试要点：**
- NF4 量化和普通 INT4 有什么区别？（NF4 基于正态分布的分位数，假设预训练权重近似正态分布）
- QLoRA 的训练方式：前向时反量化到 BF16 做计算，反向时计算梯度作用在量化权重上，LoRA 的梯度只更新 A/B
- QLoRA vs GPTQ + LoRA 的区别：QLoRA 是训练时量化，GPTQ 是推理时量化
- 为什么 QLoRA 只损失 <1% 性能？（量化信息损失主要集中在高精度权重的高位 bit，低秩微调主要在低秩方向上调整，两者不冲突）

---

## 全景对比表

| 技术 | 年份 | 可训练参数占比 | 推理延迟增加 | 上下文占用 | 存储效率 | 模型规模依赖 | 实现复杂度 | 代表作显存（7B） |
|------|------|:------------:|:-----------:|:---------:|:--------:|:----------:|:---------:|:--------------:|
| **Full Fine-tune** | 2018 | 100% | 无 | 无 | 低 | 无 | 低 | ~140 GB |
| **Adapter** | 2019 | 2-5% | 有（2-10%） | 无 | 高 | 弱 | 中 | ~30 GB |
| **Prefix Tuning** | 2021 | 0.1-1% | 几乎无 | 有（l tokens） | 高 | 中 | 中 | ~16 GB |
| **Prompt Tuning** | 2021 | 0.01-0.1% | 几乎无 | 有（l tokens） | 高 | **强** | 低 | ~16 GB |
| **LoRA** | 2021 | 0.1-0.5% | **无（可合并）** | 无 | 高 | 弱 | 低 | ~16 GB |
| **QLoRA** | 2023 | **0.1-0.5%** | 无（合并后） | 无 | **极高** | 弱 | 中 | **~8 GB** |

> 注：显存估算基于 BF16 训练，batch size=1，seq len=2048，gradient checkpointing 开启。实际值因框架实现而异。

---

## 三角权衡：参数效率 vs 效果 vs 推理延迟

```
                   参数效率（越少越好）
                    ↑
                    │
          Prompt Tuning │ LoRA/QLoRA
                    │  │
                    │  │   Adapter
                    │  │    │
                    │  │    │   Full Fine-tune
                    │  │    │    │
                    └──┴────┴────┴──→ 效果（越好→越右）
                    │
                    │                        QLoRA ── 极致参数效率
                    │                     LoRA ── 无推理延迟
                    │                Adapter ── 推理延迟可接受
                    │          Full FT ── 上限最高
                    │
                    ↓
                推理延迟（越低越好）
```

- **Quadrant I（参数高效 + 低延迟 + 效果好）**：LoRA / QLoRA ✅ 最佳平衡
- **Quadrant II（参数高效 + 低延迟 + 效果略差）**：Prompt Tuning（大模型专属）
- **Quadrant III（参数高效 + 有延迟 + 效果好）**：Adapter（折中方案）
- **Quadrant IV（全参数 + 无延迟 + 最好效果）**：Full Fine-tune（资源充足时的黄金标准）

---

## 面试核心问答

### Q1: 为什么需要 PEFT？
A: 模型规模从 BERT (110M) 增长到 GPT-4 (万亿级)，全量微调的显存/算力/存储成本不可接受。PEFT 通过冻结主干模型、只训练极少量参数（~0.1-2%），在保持接近全量微调效果的同时，将训练显存降低 10-100 倍，存储成本降低 100-10000 倍。

### Q2: LoRA 的 Intrinsic Dimension 是什么？
A: Intrinsic Dimension 指模型在下游任务上达到有效性能所需的最小子空间维度。Aghajanyan et al. (2020) 的研究表明，预训练模型的解空间维度远小于参数空间维度（例如 175B 参数的 GPT-3，其 intrinsic dimension 可能只有数百）。LoRA 直接假设 ΔW 是低秩的，用 r 维的秩去逼近这个内在维度。

### Q3: LoRA 和 Adapter 的核心区别？
A: 本质区别是**权重适配 vs 结构适配**：LoRA 在权重矩阵层面做低秩分解（ΔW = BA），推理时可合并入原权重，无额外延迟；Adapter 在模型结构层面插入新的非线性模块（bottleneck 结构），推理时必须串行计算，带来固定延迟。

### Q4: QLoRA 为什么性能损失这么小（<1%）？
A: 三个原因：(1) NF4 量化保留了权重的高信息量低位 bit，量化噪声主要在低重要性方向上；(2) LoRA 的低秩训练只在少数关键方向上调整权重，与量化噪声方向正交；(3) 训练时反量化到 BF16 做计算，前向精度接近 BF16。

### Q5: 如何选择 PEFT 方法？
A: 看三件事：**模型规模**（<1B 用 Adapter/LoRA，>10B 可考虑 Prompt Tuning）、**推理延迟要求**（在线服务选 LoRA，可接受延迟选 Adapter）、**硬件限制**（48GB + 65B 模型必须 QLoRA，否则 LoRA 即可）。

---

## 参考论文

| 技术 | 论文 | 会议 |
|------|------|------|
| Adapter | Houlsby et al., "Parameter-Efficient Transfer Learning for NLP" | ICML 2019 |
| Prefix Tuning | Li & Liang, "Prefix-Tuning: Optimizing Continuous Prompts for Generation" | ACL 2021 |
| Prompt Tuning | Lester et al., "The Power of Scale for Parameter-Efficient Prompt Tuning" | EMNLP 2021 |
| LoRA | Hu et al., "LoRA: Low-Rank Adaptation of Large Language Models" | ICLR 2022 |
| QLoRA | Dettmers et al., "QLoRA: Efficient Finetuning of Quantized Language Models" | NeurIPS 2023 |
| Intrinsic Dimension | Aghajanyan et al., "Intrinsic Dimensionality Explains the Effectiveness of Language Model Fine-Tuning" | ACL 2021 |
