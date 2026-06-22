# Adapter（2019）

## 背景/解决了什么问题
全量微调大模型成本高，需要一种参数高效的方法。

## 核心思想（一句话）
在 Transformer 层中插入小的 bottleneck 模块，只训练新增的小模块，冻结原始模型。

## 架构要点
- bottleneck 结构：降维(d→r) → 非线性 → 升维(r→d)，r << d
- 每个 Transformer 层插入两个 Adapter：Attention 之后和 FFN 之后
- 推理时无法合并到原权重，带来额外延迟

## 对比分析
| 维度 | Adapter | Full Fine-tune | LoRA |
|------|---------|---------------|------|
| 训练参数量 | ~3-5% | 100% | ~0.1-1% |
| 推理延迟 | 增加 (额外层) | 无 | 无 (可合并) |
| 效果 | 接近全量微调 | 上限基准 | 接近全量微调 |
| 适用场景 | 中等数据量 | 大数据量 | 小数据量 |

## 带来的新问题
- 推理延迟增加（无法合并到原始权重）
- 调参复杂（bottleneck 维度 r 的选择）

## 演进去向
→ LoRA 解决推理延迟问题（低秩分解可合并）
→ AdapterFusion 解决多任务问题

## 面试要点
- Adapter vs LoRA 的核心区别：Adapter 插入新层（不可合并），LoRA 并行低秩分支（可合并）
- bottleneck 维度的选择对效果的影响

## 相关知识点卡片
- LoRA
- Prefix Tuning
- Full Fine-tune
