"""知识归类 — 15 个面试类目（v0.19）

根据题库 topic 字段进行分类。
"""

CATEGORIES = [
    {"id": "python",       "name": "Python面试题",           "icon": "🐍"},
    {"id": "ml",           "name": "机器学习面试题",         "icon": "📊"},
    {"id": "dl",           "name": "深度学习面试题",         "icon": "🧠"},
    {"id": "lm_basics",    "name": "语言模型基础",           "icon": "📝"},
    {"id": "input_rep",    "name": "大模型输入表示",         "icon": "🔤"},
    {"id": "llm_theory",   "name": "大模型原理",             "icon": "⚙️"},
    {"id": "training",     "name": "训练与优化",             "icon": "🔧"},
    {"id": "finetune",     "name": "微调与对齐",             "icon": "🎯"},
    {"id": "prompt",       "name": "提示交互",               "icon": "💬"},
    {"id": "inference",    "name": "推理与部署",             "icon": "🚀"},
    {"id": "rag",          "name": "RAG与知识检索",          "icon": "📡"},
    {"id": "agent",        "name": "Agent智能体",            "icon": "🤖"},
    {"id": "eval",         "name": "模型评估",               "icon": "📋"},
    {"id": "tools",        "name": "工具与中间件",           "icon": "🔨"},
    {"id": "design",       "name": "方案设计",               "icon": "🏗️"},
]

_NAME_TO_ID = {c["name"]: c["id"] for c in CATEGORIES}
_ID_TO_NAME = {c["id"]: c["name"] for c in CATEGORIES}

# 知识点 → 类目 关键词映射
_TOPIC_KEYWORDS = {
    "eval": ["评估", "benchmark", "BLEU", "ROUGE", "perplexity", "困惑度", "MMLU", "GSM8K",
             "HumanEval", "红队", "对抗测试", "奖励模型", "LLM-as-judge"],
    "training": ["训练", "梯度", "loss", "正则化", "dropout", "过拟合", "数据并行", "模型并行",
                 "流水线并行", "ZeRO", "混合精度", "分布式训练", "学习率", "检查点"],
    "prompt": ["prompt", "few-shot", "zero-shot", "CoT", "思维链", "提示", "jailbreak",
               "DSPy", "角色扮演", "system prompt"],
    "lm_basics": ["tokenization", "BPE", "WordPiece", "SentencePiece", "MLM", "NSP",
                  "causal LM", "语言模型", "n-gram", "自回归", "自编码", "预训练目标", "masked"],
    "inference": ["推理", "部署", "量化", "蒸馏", "ONNX", "TensorRT", "KV cache", "batching",
                  "vLLM", "PagedAttention", "FlashAttention", "吞吐", "延迟"],
    "finetune": ["微调", "对齐", "LoRA", "Adapter", "Prefix", "Prompt Tuning", "RLHF", "DPO",
                 "ORPO", "SFT", "instruction tuning", "reward hacking", "PEFT", "参数高效"],
    "agent": ["Agent", "智能体", "ReAct", "tool use", "function calling", "multi-agent",
              "记忆", "规划", "任务分解", "反思", "self-critique", "错误恢复"],
    "tools": ["LangChain", "LlamaIndex", "向量数据库", "Chroma", "Pinecone", "Milvus",
              "FAISS", "Dify", "Ollama", "API网关", "流式输出", "token计数", "缓存"],
    "rag": ["RAG", "检索", "BM25", "Dense Retrieval", "Hybrid", "知识库"],
}


def categorize(topic: str) -> str:
    topic_stripped = topic.strip()
    topic_lower = topic_stripped.lower()
    if topic_stripped in _NAME_TO_ID:
        return _NAME_TO_ID[topic_stripped]
    for name, cid in _NAME_TO_ID.items():
        if name in topic_stripped or topic_stripped in name:
            return cid
    # 关键词匹配
    for cid, keywords in _TOPIC_KEYWORDS.items():
        for kw in keywords:
            if kw.lower() in topic_lower:
                return cid
    return "other"


def get_category_name(cat_id: str) -> str:
    return _ID_TO_NAME.get(cat_id, "其他")


def get_category_icon(cat_id: str) -> str:
    for c in CATEGORIES:
        if c["id"] == cat_id:
            return c["icon"]
    return "📌"


def build_dimensions(profile_topics: dict) -> list[dict]:
    dims = {}
    for c in CATEGORIES:
        dims[c["id"]] = {
            "id": c["id"], "name": c["name"], "icon": c["icon"],
            "total_score": 0.0, "total_weight": 0, "count": 0, "topics": [],
        }
    uncategorized = []
    for topic_name, info in profile_topics.items():
        dim_id = categorize(topic_name)
        avg_score = info.get("avg_score", 0)
        count = info.get("count", 0)
        if dim_id == "other":
            uncategorized.append(topic_name)
            continue
        d = dims[dim_id]
        weight = max(count, 1)
        d["total_score"] += avg_score * weight
        d["total_weight"] += weight
        d["count"] += count
        d["topics"].append(topic_name)
    result = []
    for d in dims.values():
        score = round(d["total_score"] / d["total_weight"], 1) if d["total_weight"] > 0 else 0
        result.append({"id": d["id"], "name": d["name"], "icon": d["icon"],
                       "score": score, "count": d["count"], "topics": d["topics"]})
    if uncategorized:
        import logging
        logging.getLogger(__name__).warning(f"未归类知识点: {uncategorized}")
    return result
