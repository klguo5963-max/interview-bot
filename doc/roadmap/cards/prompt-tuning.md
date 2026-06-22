# Prompt Tuning（2021）

## 背景/解决了什么问题
Prefix Tuning 需要在每层加可学习向量，实现复杂。是否有更简化的方式——只在输入层做文章？

## 核心思想（一句话）
在 Embedding 层输出后拼接可学习的 soft prompt tokens 作为输入，冻结全部预训练参数，只训练这些 prompt 向量。

## 架构要点
- 仅在输入 Embedding 后拼接 soft prompt（长度 l 通常为 5~500 个 token），不修改任何 Transformer 层内部结构
- 不需要 MLP 重参数化（区别于 Prefix Tuning），直接学习 prompt 嵌入向量
- prompt tokens 通过第一层 Transformer 后影响后续所有层的表示
- 模型规模越大效果越好——参数规模 ≥10B 时 Prompt Tuning 效果接近全量微调；小模型（<1B）效果差
- 训练时每个任务只需要保存一组 prompt 向量（极小存储代价）

## 对比分析
| 维度 | Prompt Tuning | Prefix Tuning | Adapter |
|------|---------------|--------------|---------|
| 插入位置 | 仅输入层 Embedding 后 | 每层 Attention 的 K/V | 每层 Attention 和 FFN 后 |
| 参数量 | ~0.01-0.1% | ~0.1-3% | ~3-5% |
| 训练难度 | 低（无 MLP、无结构修改） | 中（需 MLP 初始化） | 中（需设计 bottleneck） |
| 推理延迟 | 无增加 | 几乎无增加（可预计算） | 增加（额外层计算） |
| 模型规模依赖 | 强依赖（≥10B 才有效） | 较弱依赖 | 较弱依赖 |
| 效果上限 | 高（大模型下接近全量微调） | 高（每层可调，表达力强） | 中高 |
| 实现复杂度 | 最低 | 中 | 中 |

## 带来的新问题
- 小模型效果差——需要 10B+ 参数规模才能接近全量微调效果
- 输入序列长度被 prompt token 占用，可用上下文窗口减少
- prompt 长度 l 对效果有影响，但搜索空间比 Prefix Tuning 小
- 对初始化敏感——随机初始化 vs 词汇表初始化对收敛速度影响大

## 演进去向
→ P-Tuning v2 结合 Prefix Tuning 和 Prompt Tuning 的优点，在每层加入可学习 prompt（本质等价于 Prefix Tuning）
→ 启发后来的 soft prompt 相关工作如 Multitask Prompt Tuning、SPoT

## 面试要点
- Prompt Tuning 与 Prefix Tuning 的核心区别：Prompt Tuning 只在输入层加 soft prompt，Prefix Tuning 在每层 K/V 加——前者更简单但表达力弱于后者
- 为什么大模型效果更好？（模型容量大，soft prompt 可以通过深层 Transformer 充分传播；小模型表示能力有限，仅靠输入层扰动难以改变深层分布）
- 与 hard prompt（手工设计 prompt）的区别：soft prompt 是连续可微向量，可梯度下降优化；hard prompt 是离散 token，需搜索
- Prompt Tuning vs In-Context Learning：Prompt Tuning 训练少量参数适配任务，ICL 不训练直接推理
- 训练时 prompt 参数与 Embedding 层维度一致，直接拼接即可

## 相关知识点卡片
- Prefix Tuning
- Adapter
- P-Tuning v2
- LoRA
