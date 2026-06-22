# Prefix Tuning（2021）

## 背景/解决了什么问题
全量微调大模型需要更新全部参数，存储和部署代价高；Prompt Tuning 只在输入层加 soft prompt，表达能力有限，难以充分适配下游任务。

## 核心思想（一句话）
在 Transformer 每一层的 hidden state 前拼接可训练的 prefix 向量，只训练这些 prefix 参数，冻结原始模型。

## 架构要点
- 每层 Transformer 的 Key 和 Value 前各拼接一组 prefix 向量（长度为 l，维度为 d）
- prefix 参数通过一个小的 MLP（reparameterization）初始化，训练稳定后再直接使用 prefix 参数
- 训练时 prefix 参数参与 Attention 计算，隐式影响所有层的表示
- 推理时 prefix 参数可预计算，延迟增加极小

## 对比分析
| 维度 | Prefix Tuning | Adapter | Prompt Tuning |
|------|--------------|---------|---------------|
| 参数量 | ~0.1-3% | ~3-5% | ~0.01-0.1% |
| 插入位置 | 每层 Attention 的 K/V | 每层 Attention 和 FFN 后 | 仅输入层 embedding |
| 推理延迟 | 几乎无增加（可预计算） | 增加（额外层计算） | 无增加 |
| 效果上限 | 高（每层可调，表达力强） | 中高 | 较低（仅输入层可调）|
| 适用场景 | 中等数据量、追求效果 | 中等数据量 | 小数据量、快速实验 |

## 带来的新问题
- prefix 长度 l 是超参数，调优成本较高
- prefix 本质是连续向量，可解释性差
- 不同任务需要不同长度的 prefix，难以统一配置

## 演进去向
→ Prompt Tuning 简化到仅输入层（更轻量但表达力下降）
→ P-Tuning v2 把 Prefix Tuning 的思路推广到所有层，与 Prefix Tuning 本质等价
→ LoRA 用低秩分解替代 prefix，更简洁且可合并权重

## 面试要点
- Prefix Tuning 与 Prompt Tuning 的核心区别：Prefix Tuning 影响每层 Attention，Prompt Tuning 只影响输入 embedding
- 为什么 prefix 要放在 K/V 而不是 Q——让 prefix 作为"上下文"被查询，而非主动参与
- reparameterization（MLP 初始化）的作用——防止 prefix 训练初期梯度不稳定
- 与 Adapter 的本质差异：Adapter 插入新层增加计算量，Prefix Tuning 修改 Attention 计算几乎不增加延迟

## 相关知识点卡片
- Adapter
- Prompt Tuning
- LoRA
- P-Tuning v2
