"""题库管理 — 题目积累、去重、上传合并

数据存储在 data/questions.json，格式：
[
  {"id": "uuid", "question": "...", "answer": "...", "topic": "...", "source": "history|upload", "date": "2026-05-30"}
]
"""
import json
import hashlib
import logging
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent / "data"
BANK_FILE = DATA_DIR / "questions.json"


def _ensure_bank():
    """确保题库文件存在"""
    DATA_DIR.mkdir(exist_ok=True)
    if not BANK_FILE.exists():
        with open(BANK_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)


def load_bank() -> list[dict]:
    """加载完整题库"""
    _ensure_bank()
    try:
        with open(BANK_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return []


def save_bank(questions: list[dict]):
    """保存完整题库"""
    _ensure_bank()
    with open(BANK_FILE, "w", encoding="utf-8") as f:
        json.dump(questions, f, ensure_ascii=False, indent=2)


def get_topics_covered() -> str:
    """返回已覆盖的知识点列表字符串，用于 prompt 注入"""
    bank = load_bank()
    topics = set()
    for q in bank:
        if q.get("topic"):
            topics.add(q["topic"])
    if topics:
        return "、".join(sorted(topics))
    return ""


def get_asked_questions(limit: int = 30) -> list[str]:
    """返回最近问过的题目文本列表，用于 prompt 避免重复

    Args:
        limit: 最多返回多少道题

    Returns:
        题目文本列表（最新的排前面）
    """
    bank = load_bank()
    # 按 date 倒序
    sorted_bank = sorted(bank, key=lambda q: q.get("date", ""), reverse=True)
    return [q["question"] for q in sorted_bank if q.get("question")][:limit]


def add_question(question_text: str, answer_text: str = "",
                 topic: str = "", source: str = "history"):
    """向题库添加一条题目（自动去重）"""
    bank = load_bank()

    # 去重：按问题文本比较
    for existing in bank:
        if existing["question"] == question_text:
            return False

    new_id = str(uuid.uuid4())[:8]
    bank.append({
        "id": new_id,
        "question": question_text,
        "answer": answer_text,
        "topic": topic,
        "source": source,
        "date": datetime.now().strftime("%Y-%m-%d"),
    })
    save_bank(bank)
    return new_id


def add_questions_from_history():
    """从 data/*.json 历史记录中提取题目"""
    added = 0
    for f in sorted(DATA_DIR.glob("*.json")):
        if f.name == "questions.json":
            continue
        try:
            with open(f, "r", encoding="utf-8") as fh:
                record = json.load(fh)
            for round_data in record.get("rounds", []):
                q = round_data.get("question") or {}
                if q.get("question"):
                    if add_question(q["question"], q.get("answer", ""),
                                    source="history"):
                        added += 1
        except Exception:
            pass
    if added:
        logger.info(f"从历史记录中提取 {added} 道题到题库")
    return added


def import_parsed(items: list[dict]) -> int:
    """从 LLM 解析结果导入题目

    Args:
        items: [{question, answer, topic}] 格式的列表

    Returns:
        实际新增的题目数量
    """
    added = 0
    for item in items:
        if not isinstance(item, dict) or not item.get("question"):
            continue
        if add_question(
            item["question"],
            item.get("answer", ""),
            item.get("topic", ""),
            source="upload",
        ):
            added += 1
    return added


def import_from_json(file_path: str) -> int:
    """从用户上传的 JSON 文件导入题目

    JSON 格式：[{"question": "...", "answer": "...", "topic": "..."}]
    """
    with open(file_path, "r", encoding="utf-8") as f:
        items = json.load(f)

    if not isinstance(items, list):
        raise ValueError("JSON 必须是数组格式")

    added = 0
    for item in items:
        if not isinstance(item, dict) or not item.get("question"):
            continue
        if add_question(
            item["question"],
            item.get("answer", ""),
            item.get("topic", ""),
            source="upload",
        ):
            added += 1

    return added


# ── 优先级分级与覆盖度追踪（v0.9）──

PRIORITY_RULES: list[tuple[list[str], str]] = [
    # P1 先检查，避免子串冲突（如 "vllm" 误匹配 "llm"）
    # P1：高频追问（70%+ 概率）— market-analysis.md §六
    (["java", "go", "golang",
      "fastapi", "django", "spring", "flask",
      "mysql", "postgresql", "redis",
      "vllm", "sglang", "ollama",
      "mcp", "a2a", "微服务",
      "量化", "蒸馏", "推理优化",
      "kvcache", "kv cache", "flash attention",
      "语义缓存", "评估",
      "lora", "微调",
      "多智能体", "并发", "队列",
      "高可用", "熔断", "降级"], "P1"),
    # P0：必问（90%+ 概率）— market-analysis.md §六
    (["python", "rag", "检索", "分块", "rerank",
      "agent", "智能体",
      "prompt", "提示工程", "提示词",
      "docker", "linux",
      "大模型", "langchain", "dify", "langgraph",
      "function calling", "tool calling",
      "milvus", "weaviate", "pinecone", "向量数据库"], "P0"),
    # P2：加分题（差异化）
    (["k8s", "kubernetes",
      "kafka", "rabbitmq", "flink", "hive",
      "vue", "react",
      "cuda", "tensorrt", "deepseek", "fsdp",
      "多模态",
      "a/b测试", "ab测试",
      "阿里云", "eci", "cr", "cicd"], "P2"),
]

COVERAGE_FILE = DATA_DIR / "coverage.json"


def grade_question(topic: str) -> str:
    """根据知识点返回优先级 P0/P1/P2

    Args:
        topic: 知识点名称

    Returns:
        "P0" / "P1" / "P2"
    """
    if not topic:
        return "P2"
    topic_lower = topic.lower().strip()
    for keywords, priority in PRIORITY_RULES:
        for kw in keywords:
            if kw in topic_lower:
                return priority
    return "P2"


def grade_all_questions():
    """对题库所有题目进行分级，写入 priority 字段"""
    bank = load_bank()
    changed = 0
    for q in bank:
        t = q.get("topic", "").strip()
        p = grade_question(t)
        if q.get("priority") != p:
            q["priority"] = p
            changed += 1
    if changed:
        save_bank(bank)
        logger.info(f"题库分级完成: {changed} 道题更新优先级")


def _load_coverage() -> dict:
    """加载覆盖度数据"""
    _ensure_bank()
    try:
        with open(COVERAGE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return {"question_stats": {}, "version": 1}


def _save_coverage(data: dict):
    """保存覆盖度数据"""
    _ensure_bank()
    with open(COVERAGE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_questions_for_round(count: int = 5, unasked_only: bool = False) -> list[dict]:
    """按优先级 + 覆盖度选取题目

    策略：P0 约 60%、P1 约 30%、P2 约 10%。
    同级内选 times_asked 最少的。如果某级不够，从下级补。

    Args:
        count: 需要选取的题目数量
        unasked_only: 全维模式用，只选从未出过的题

    Returns:
        按出题顺序排列的题目列表（每题含 priority 字段）
    """
    bank = load_bank()
    coverage = _load_coverage()
    stats = coverage.get("question_stats", {})

    if unasked_only:
        # 全维模式：先保证6个维度各1题，再按优先级补剩余
        from tools.knowledge_tree import categorize

        unasked = [q for q in bank if stats.get(q["id"], {}).get("times_asked", 0) == 0]

        # 按维度分组
        by_dim: dict[str, list[dict]] = {}
        for q in unasked:
            dim_id = categorize(q.get("topic", ""))
            by_dim.setdefault(dim_id, []).append(q)

        # 每维按 depth ASC + 优先级 ASC 排序
        sort_key = lambda q: (
            q.get("depth", 1),
            {"P0": 0, "P1": 1, "P2": 2}.get(q.get("priority", grade_question(q.get("topic", ""))), 3),
        )
        for dim_id in by_dim:
            by_dim[dim_id].sort(key=sort_key)

        selected = []
        # 第一轮：每个维度挑 1 道
        dim_names = list(by_dim.keys())
        for dim_id in dim_names:
            if len(selected) >= count:
                break
            if by_dim[dim_id]:
                selected.append(by_dim[dim_id].pop(0))

        # 第二轮：从剩余未选中补足到 count（depth ASC + 优先级 ASC）
        remainder = [q for pile in by_dim.values() for q in pile]
        remainder.sort(key=sort_key)
        selected.extend(remainder[:count - len(selected)])

        return selected[:count]

    # 按优先级分组
    by_priority = {"P0": [], "P1": [], "P2": []}
    for q in bank:
        p = q.get("priority", grade_question(q.get("topic", "")))
        if p in by_priority:
            by_priority[p].append(q)

    # 同级内按 times_asked 排序（少的优先）
    for p in by_priority:
        by_priority[p].sort(key=lambda q: stats.get(q["id"], {}).get("times_asked", 0))

    # 分配比例
    ratios = {"P0": 0.6, "P1": 0.3, "P2": 0.1}
    selected = []
    remaining_count = count

    for p in ["P0", "P1", "P2"]:
        n = max(1, int(count * ratios[p]))
        if p == "P2":
            n = remaining_count  # 最后一级拿剩余
        pool = by_priority[p]
        pick = pool[:min(n, len(pool))]
        selected.extend(pick)
        remaining_count -= len(pick)

    # 如果不够 count，从所有题中补
    if len(selected) < count:
        all_sorted = sorted(bank, key=lambda q: stats.get(q["id"], {}).get("times_asked", 0))
        for q in all_sorted:
            if q not in selected and len(selected) < count:
                selected.append(q)

    return selected[:count]


def update_coverage(qids: list[str]):
    """记录哪些题目被出过了

    Args:
        qids: 本轮被出过的题目 ID 列表
    """
    coverage = _load_coverage()
    stats = coverage.setdefault("question_stats", {})
    today = datetime.now().strftime("%Y-%m-%d")
    for qid in qids:
        if qid not in stats:
            stats[qid] = {"times_asked": 0, "last_asked": ""}
        stats[qid]["times_asked"] += 1
        stats[qid]["last_asked"] = today
    _save_coverage(coverage)


BACKFILL_PROMPT = """你是一位AI面试导师考官，请综合候选人的回答和你的评价意见，生成一份适合面试准备的完整参考答案。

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
- 直接输出答案内容，不要前缀"""


async def backfill_answers(
    rounds: list,
    asked_qids: list[str],
    llm,
) -> int:
    """面试后用LLM综合生成答案并回填题库

    对于回答过的题目，如果题库中 answer 为空，调用 LLM 综合
    (候选回答 + 评价意见) 生成完善答案。

    Args:
        rounds: 面试轮次记录，每个元素需有 question/question/answer/evaluation
        asked_qids: 本轮出过的题库题目 ID
        llm: LLMClient 实例

    Returns:
        实际更新的题目数量
    """
    bank = load_bank()
    bank_by_id = {q.get("id", ""): q for q in bank if q.get("id")}
    updated = 0

    for qid in asked_qids:
        bq = bank_by_id.get(qid)
        if bq is None or bq.get("answer", "").strip():
            continue  # 不在题库中或已有答案，跳过

        # 在 rounds 中找到匹配的回答（模糊匹配，兼容文本微小差异）
        match = None
        bq_text = bq.get("question", "")
        for r in rounds:
            q_text = r.question.question if hasattr(r, "question") else ""
            clean = q_text.replace("[基础] ", "").replace("[项目] ", "")
            # 精确匹配 或 包含匹配（任一方向）
            if clean == bq_text or q_text == bq_text or bq_text in clean or clean in bq_text:
                match = r
                break
        if match is None:
            # 兜底：按标准化文本匹配（去空白+统一标点）
            import re as _re
            def _norm(t: str) -> str:
                t = _re.sub(r"\s+", " ", t.strip())
                for a, b in [('（','('), ('）',')'), ('\u201c',"'"), ('\u201d',"'"),
                             ('\u2018',"'"), ('\u2019',"'"), ('：',':'), ('？','?'),
                             ('，',','), ('。','.'), ('；',';')]:
                    t = t.replace(a, b)
                return t
            bq_norm = _norm(bq_text)
            for r in rounds:
                q_text = r.question.question if hasattr(r, "question") else ""
                clean = q_text.replace("[基础] ", "").replace("[项目] ", "")
                if _norm(clean) == bq_norm:
                    match = r
                    break
        if match is None:
            continue

        # 构造 LLM 输入
        eval_data = match.evaluation
        input_text = BACKFILL_PROMPT.format(
            question=bq["question"],
            answer=match.answer or "(未作答)",
            score=eval_data.score if eval_data else 0,
            highlights=getattr(eval_data, "highlights", "") or "",
            missing_points=getattr(eval_data, "missing_points", "") or "",
            improvement=getattr(eval_data, "improvement", "") or "",
        )

        try:
            messages = [{"role": "system", "content": "你是一个AI面试导师考官，擅长生成面试参考答案。"},
                        {"role": "user", "content": input_text}]
            result = await llm.call(messages=messages)
            answer_text = result.strip() if isinstance(result, str) else str(result)
            bq["answer"] = answer_text
            updated += 1
        except Exception as e:
            logger.warning(f"生成答案失败 (qid={qid}): {e}")

    if updated:
        save_bank(bank)
        logger.info(f"答案回填完成: {updated} 道题")
    return updated



# ── 深度分级（v0.13）──

DEPTH_RULES: list[tuple[list[str], int]] = [
    # L1：概念理解 — 是什么、为什么、定义、基本流程
    (["什么是", "定义", "概念", "原理", "基本", "核心思想",
      "请解释", "请介绍", "简述", "概括", "是什么", "为什么",
      "核心工作流程", "主要作用", "请描述", "阐述"], 1),
    # L2：应用实践 — 怎么用、怎么选、组件对比
    (["如何", "怎么", "实现", "选择", "对比", "比较", "应用",
      "实践", "开发", "集成", "框架", "搭建", "适用场景",
      "使用", "调用", "配置", "部署"], 2),
    # L3：原理深挖 — 机制细节、对比分析、优化
    (["机制", "深层", "优化", "性能", "瓶颈", "调优",
      "策略", "权衡", "设计模式", "原理实现",
      "改进", "解决方案", "挑战"], 3),
    # L4：优化进阶 — 高阶优化、前沿方案、架构
    (["高级", "前沿", "大规模", "分布式", "高可用",
      "架构设计", "最佳实践", "实战", "深度优化",
      "SLA", "监控", "生产环境"], 4),
]


def grade_depth(question_text: str) -> int:
    """根据题目文本判断知识深度等级 (1-4)

    L1=概念理解, L2=应用实践, L3=原理深挖, L4=优化进阶

    Args:
        question_text: 题目文本

    Returns:
        1-4 的深度等级
    """
    q_lower = question_text.lower().strip()
    for keywords, depth in DEPTH_RULES:
        for kw in keywords:
            if kw in q_lower:
                return depth
    return 1  # 默认 L1


def grade_depth_all():
    """对题库所有题目进行深度分级，写入 depth 字段"""
    bank = load_bank()
    changed = 0
    for q in bank:
        d = grade_depth(q.get("question", ""))
        if q.get("depth") != d:
            q["depth"] = d
            changed += 1
    if changed:
        save_bank(bank)
        logger.info(f"深度分级完成: {changed} 道题更新 depth")
    return changed


# ── 关键词匹配去重（v0.16）──

STOP_WORDS = frozenset({
    "什么是", "请解释", "请介绍", "简述", "概述",
    "如何", "怎么", "为什么", "有哪些", "什么",
    "区别", "关系", "对比", "分析", "说明",
    "你的", "在", "了", "的", "和", "与", "或",
    "一个", "可以", "需要", "使用", "用来", "用于",
    "请", "吗", "呢", "等", "及", "之", "对", "从",
    "到", "把", "被", "让", "给", "向", "以", "为",
    "会", "能", "要", "该", "这个", "那个", "哪些",
})


def _extract_keywords(text: str) -> set[str]:
    """从题目文本中提取有区分度的关键词
    
    先按中英文标点和空格分割，再按中文连词（的、和、与、在）二次拆分。
    """
    # 一级分割：标点+空格
    for ch in "，。？、；：""''\u2018\u2019\u201c\u201d【】[]()（）,.;:?!\t\n\r":
        text = text.replace(ch, " ")
    parts = text.split()

    # 二级分割：中文连词
    result = set()
    for p in parts:
        for sep in "的、与和或在是于及之对到把被让给向以为会能要该这那":
            p = p.replace(sep, " ")
        for token in p.split():
            token = token.strip()
            if len(token) >= 2 and token not in STOP_WORDS:
                result.add(token)
    return result


def mark_related_asked(rounds: list, asked_qids: list[str] | None = None) -> int:
    """根据本轮回答过的题目文本，标记题库中文本相似的题目为已出

    关键词匹配规则：共享 ≥2 个关键词，或共享 1 个 ≥4 字的关键词，即认为相关。

    Args:
        rounds: 面试轮次记录列表
        asked_qids: 已追踪的题目 ID 列表（排除自身）

    Returns:
        新标记的题目数量
    """
    if not rounds:
        return 0

    # 1. 收集本轮所有题目文本的关键词
    asked_keywords: set[str] = set()
    for r in rounds:
        q = getattr(r, "question", None)
        qtext = getattr(q, "question", "") if q else ""
        clean = qtext.replace("[基础] ", "").replace("[项目] ", "")
        if clean:
            asked_keywords |= _extract_keywords(clean)

    if not asked_keywords:
        return 0

    # 2. 在题库中查找文本相似的题目
    bank = load_bank()
    asked_set = set(asked_qids or [])
    extra_ids: list[str] = []

    for bq in bank:
        qid = bq.get("id", "")
        if not qid or qid in asked_set:
            continue

        qtext = bq.get("question", "")
        if not qtext:
            continue

        q_keywords = _extract_keywords(qtext)
        shared = asked_keywords & q_keywords

        # 匹配规则：共享 ≥2 个关键词，或共享 1 个 ≥3 字的关键词
        long_shared = {k for k in shared if len(k) >= 3}
        if len(shared) >= 2 or len(long_shared) >= 1:
            extra_ids.append(qid)

    # 3. 标记为已出
    if extra_ids:
        update_coverage(extra_ids)
        logger.info(f"关键词匹配标记 {len(extra_ids)} 道相关题目为已出: "
                     f"{[b[:30] for b in extra_ids[:5]]}{'...' if len(extra_ids) > 5 else ''}")

    return len(extra_ids)


def get_category_questions(category_name: str) -> list[dict]:
    """按类目取题，仅返回未出过的题

    Args:
        category_name: 类目名称，如 "大模型原理"

    Returns:
        该类目下所有**未出过**的题目
        如果全部已出过，则返回全部（轮转）
    """
    from tools.knowledge_tree import CATEGORIES, categorize

    # 找类目 ID
    target_id = None
    for c in CATEGORIES:
        if c["name"] == category_name:
            target_id = c["id"]
            break
    if target_id is None:
        return []

    bank = load_bank()
    coverage = _load_coverage()
    stats = coverage.get("question_stats", {})

    # 过滤该类目下的题
    cat_questions = [q for q in bank if categorize(q.get("topic", "")) == target_id]

    # 分离未出过的和已出过的
    unasked = [q for q in cat_questions if stats.get(q["id"], {}).get("times_asked", 0) == 0]
    asked = [q for q in cat_questions if stats.get(q["id"], {}).get("times_asked", 0) > 0]

    if unasked:
        return unasked  # 优先出未出过的
    return asked  # 全部出完了，轮转


def get_category_total(category_name: str) -> int:
    """获取某类目下的总题目数"""
    from tools.knowledge_tree import CATEGORIES, categorize
    target_id = None
    for c in CATEGORIES:
        if c["name"] == category_name:
            target_id = c["id"]
            break
    if target_id is None:
        return 0
    bank = load_bank()
    return sum(1 for q in bank if categorize(q.get("topic", "")) == target_id)


def is_category_full(category_name: str) -> bool:
    """判断某个类目的所有题目是否都已被出过（全覆盖）

    Args:
        category_name: 类目名称，如 "大模型原理"

    Returns:
        True 如果该类目所有题目都已出过至少一次
    """
    from tools.knowledge_tree import CATEGORIES, categorize

    target_id = None
    for c in CATEGORIES:
        if c["name"] == category_name:
            target_id = c["id"]
            break
    if target_id is None:
        return False

    bank = load_bank()
    coverage = _load_coverage()
    stats = coverage.get("question_stats", {})

    for q in bank:
        if categorize(q.get("topic", "")) == target_id:
            if stats.get(q["id"], {}).get("times_asked", 0) == 0:
                return False  # 还有未出过的
    return True  # 全部已出


# ── 项目题去重机制（v0.14）──

ASKED_PROJECT_FILE = DATA_DIR / "asked_project.json"


def _resume_hash(resume: str) -> str:
    """简历指纹，用于去重索引"""
    return hashlib.md5(resume.encode()).hexdigest()[:12]


def load_asked_project_directions(resume: str) -> list[str]:
    """加载已问过的项目题方向

    Args:
        resume: 简历文本

    Returns:
        已问过的方向列表，如 ["RAG分块策略", "ChromaDB vs Milvus"]
    """
    if not ASKED_PROJECT_FILE.exists():
        return []
    try:
        with open(ASKED_PROJECT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get(_resume_hash(resume), {}).get("covered_directions", [])
    except Exception:
        return []


def save_asked_project_directions(resume: str, directions: list[str]):
    """记录本轮问过的项目方向

    Args:
        resume: 简历文本
        directions: 本轮出题的方向列表
    """
    data = {}
    if ASKED_PROJECT_FILE.exists():
        try:
            with open(ASKED_PROJECT_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            pass
    key = _resume_hash(resume)
    data[key] = {
        "last_asked": datetime.now().strftime("%Y-%m-%d"),
        "covered_directions": directions,
    }
    with open(ASKED_PROJECT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

