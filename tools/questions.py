"""出题工具函数 — 根据简历+JD 生成面试题

纯函数，无类封装。输入简历+JD，输出题目列表。
"""
import json
from pathlib import Path
from typing import Optional
import logging

from pydantic import BaseModel

from schema.config import SystemConfig

logger = logging.getLogger(__name__)
from schema.question import QuestionItem, QuestionList
from tools.llm_client import LLMClient, LLMClient as _LLMClient

# ── Prompt ──

TOPIC_EXTRACT_PROMPT = """你是一位技术招聘专家，擅长从简历和岗位描述中提取面试需要考察的知识点。

请根据【简历】和【岗位描述】，列出待考察的技术知识点清单。
要求：
1. 每个知识点必须严格来自【岗位描述】中明确列出的技术要求和职责方向
2. 优先提取岗位的核心技术领域，而非通用基础设施
3. 如果岗位描述中提及了具体技术组件（如MySQL、Redis），只提取与岗位核心技术方向相关的部分
4. 输出3-6个知识点即可，确保每个都是该岗位真正需要深入考察的方向
5. 用中文输出，每行一个知识点"""

QUESTION_PROMPT = """你是一位资深技术面试官，擅长根据岗位要求和技术知识点出题。

请根据给定的【背景信息】和【知识点清单】，生成若干道面试题。

要求：
1. 每道题包含「问题」和「参考答案」两部分
2. 题目要有层次：基础题考察概念理解，进阶题考察原理和最佳实践
3. 参考答案应准确、简洁，直击要点
4. 题目数量为3-5道，覆盖给定的知识点
6. 用中文出题和回答，口语化表达，搭配专业名词
7. 题目和参考答案都不要出现代码，用文字描述即可
8. 参考回答要像面试中口头叙述一样自然，而非书面文档
9. 输出 JSON 格式：{"questions": [{"question": "...", "answer": "...", "topic": "...", "priority": "P0"}]}
10. topic 字段标明该题对应的知识点（从给定的知识点清单中选择最匹配的一个）
11. priority 字段标明该题的面试高频优先级：P0=必问（RAG/Agent/Prompt/向量数据库/Docker/Python）、P1=高频追问（vLLM/LoRA/多智能体/并发/高可用）、P2=加分题（CUDA/多模态/K8s/大数据）
12. depth 字段标明该题的知识深度等级：1=概念理解（定义/原理）、2=应用实践（选型/实现）、3=原理深挖（机制/优化）、4=优化进阶（高阶/架构）
13. 输出完整 JSON 数组，depth 对同一个知识点要尽量从 L1 到 L4 逐步深入"""


# ── 工具函数 ──


async def extract_topics(
    resume: str,
    jd: str,
    llm: _LLMClient,
) -> list[str]:
    """从简历和 JD 中提取技术知识点"""
    input_text = f"简历：{resume}\n\n岗位描述：{jd}"
    messages = [
        {"role": "system", "content": TOPIC_EXTRACT_PROMPT},
        {"role": "user", "content": input_text},
    ]
    raw = await llm.call(messages=messages)
    topics = [
        line.strip().lstrip("0123456789.、- ")
        for line in str(raw).strip().split("\n")
        if line.strip()
    ]
    return topics


async def generate_questions(
    resume: str,
    jd: str,
    topics: list[str],
    llm: _LLMClient,
    num_questions: int = 5,
    covered_topics: str = "",
    weakness_weights: list[tuple[str, float]] | None = None,
    asked_questions: list[str] | None = None,
) -> list[QuestionItem]:
    """生成面试题

    Args:
        covered_topics: 已覆盖的知识点列表字符串，LLM 会优先选择未覆盖方向
        weakness_weights: 按 weakness 降序排列的 (topic, weight) 列表，
                         弱点越高的知识点出题优先级越高
        asked_questions: 已经问过的题目列表，LLM 会避免出相同题目
    """
    background = f"简历：{resume}\n岗位描述：{jd}"

    # 如果有弱点权重，按权重顺序排列知识点
    if weakness_weights:
        ordered = [t for t, _ in weakness_weights if t in topics]
        remaining = [t for t in topics if t not in ordered]
        ordered_topics = ordered + remaining
    else:
        ordered_topics = topics

    input_text = (
        f"背景信息：{background}\n\n"
        f"知识点清单：{'、'.join(ordered_topics)}"
    )

    if covered_topics:
        input_text += (
            f"\n\n注意：以下知识点已经考察过了，请优先选择其他方向出题：{covered_topics}"
        )

    if weakness_weights:
        weak_items = [f"{t}(弱点{w})" for t, w in weakness_weights if t in topics]
        if weak_items:
            input_text += (
                f"\n\n考察优先级（按弱点从高到低排列，越靠前的越优先出题）：\n"
                f"{' → '.join(weak_items)}"
            )

    if asked_questions:
        input_text += (
            f"\n\n以下题目已经问过了，请出全新的题目，不要与以下题目重复：\n"
        )
        for aq in asked_questions[:15]:
            input_text += f"- {aq[:60]}\n"

    messages = [
        {"role": "system", "content": QUESTION_PROMPT},
        {"role": "user", "content": input_text},
    ]
    result = await llm.call(messages=messages, response_format=QuestionList)
    questions: list[QuestionItem] = list(result.questions)  # type: ignore
    return questions[:num_questions]


# ── 项目技术提取 ──

EXTRACT_PROJECT_PROMPT = """你是一位技术面试官。请从以下简历中提取候选人的项目经验。
对于每个项目，提取技术栈、规模和你的角色。

输出 JSON 格式：
{"projects": [
  {
    "name": "项目名称",
    "tech": ["技术1", "技术2"],
    "scale": "规模/指标（如日活10万，QPS 1000）",
    "role": "角色（如核心开发、架构设计）"
  }
]}

如果简历中没有明确的项目描述，返回 {"projects": []}"""


class _ProjectTech(BaseModel):
    name: str
    tech: list[str] = []
    scale: str = ""
    role: str = ""


class _ProjectList(BaseModel):
    projects: list[_ProjectTech]


async def extract_project_tech(
    resume: str,
    llm: _LLMClient,
) -> list[dict]:
    """从简历中提取结构化项目技术栈

    Args:
        resume: 简历文本

    Returns:
        [{name, tech, scale, role}] 列表
    """
    if not resume.strip():
        return []

    messages = [
        {"role": "system", "content": EXTRACT_PROJECT_PROMPT},
        {"role": "user", "content": f"简历内容：\n\n{resume}"},
    ]
    try:
        result = await llm.call(messages=messages, response_format=_ProjectList)
        parsed: _ProjectList = result  # type: ignore
        items = []
        for p in parsed.projects:
            items.append({
                "name": p.name,
                "tech": p.tech,
                "scale": p.scale,
                "role": p.role,
            })
        return items
    except Exception as e:
        logger.exception("提取项目技术栈失败")
        return []


# ── 项目深度分析（v0.14）──


class _DeepProject(BaseModel):
    name: str
    tech: list[str] = []
    architecture: str = ""
    decision: str = ""
    constraints: str = ""
    challenges: str = ""
    role: str = ""


class _DeepProjectList(BaseModel):
    projects: list[_DeepProject]


DEEP_ANALYSIS_PROMPT = """你是一位技术面试官，正在深度分析候选人的简历项目。
请从简历中提取每个项目的深度信息，严格按以下 JSON 字段名输出：

- name: 项目名称
- tech: 技术栈（列表）
- architecture: 系统架构描述
- decision: 关键设计决策
- constraints: 规模和约束条件（QPS/延迟/用户量）
- challenges: 核心挑战
- role: 候选人的角色

输出 JSON: {"projects": [{"name": "...", "tech": ["..."], "architecture": "...", "decision": "...", "constraints": "...", "challenges": "...", "role": "..."}]}"""


async def analyze_project_deep(
    resume: str,
    llm: LLMClient,
) -> list[dict]:
    """深度分析简历中的项目

    返回比 extract_project_tech() 更丰富的信息，
    包括架构/决策/约束/挑战。

    Returns:
        [{name, tech, architecture, decision, constraints, challenges, role}]
    """
    if not resume.strip():
        return []

    messages = [
        {"role": "system", "content": DEEP_ANALYSIS_PROMPT},
        {"role": "user", "content": f"简历内容：\n\n{resume}"},
    ]
    try:
        result = await llm.call(messages=messages, response_format=_DeepProjectList)
        parsed: _DeepProjectList = result  # type: ignore
        items = []
        for p in parsed.projects:
            items.append({
                "name": p.name,
                "tech": p.tech,
                "architecture": p.architecture,
                "decision": p.decision,
                "constraints": p.constraints,
                "challenges": p.challenges,
                "role": p.role,
            })
        return items
    except Exception as e:
        logger.exception("深度分析项目失败")
        return []


# ── 全项目题出题（v0.14）──


class _ProjectQuestionItem(BaseModel):
    question: str
    topic: str
    question_type: str  # implementation | technology_selection | challenge
    priority: str = "P0"
    depth: int = 2


class _ProjectQuestionList(BaseModel):
    questions: list[_ProjectQuestionItem]


PROJECT_QUESTION_PROMPT = """你是一位资深技术面试官，正在针对候选人的具体项目经验进行深度面试。

请基于以下【项目深度分析】和【岗位描述】，生成 3-5 道全项目面试题。

每道题必须严格绑定项目的具体信息，模板示例：
- "在你们的{{project_name}}项目中，{{architecture}}这个架构下，{{specific_tech}}具体是怎么实现的？遇到什么坑？"
- "你们{{project_name}}项目为什么选择用{{specific_tech_A}}而不是{{specific_tech_B}}？当时的技术决策过程是怎样的？"
- "{{project_name}}项目在{{constraints}}这个约束条件下，{{architecture}}的设计做了哪些取舍？"
- "你在{{project_name}}中负责{{role}}，具体写了哪些模块？有没有遇到{{challenges}}相关的挑战？"

出题原则：
1. 每道题必须提到项目名称（从项目深度分析中提取）
2. 每道题必须绑定项目分析中提到的具体技术栈/架构/决策/约束
3. 三类型配比：实现细节(40%) + 技术选型(30%) + 痛点与挑战(30%)
4. 不要出"你认为XX是什么意思"这类概念题——只问项目实际做了什么
5. 不出与【已覆盖方向】重复的题
6. 如果项目分析中有足够信息（架构/决策/约束/挑战），优先出"实现细节"和"痛点挑战"类问题

每道题附带 question_type 字段：
- implementation: 项目实现细节（具体怎么做的、遇到什么问题）
- technology_selection: 技术选型与决策（为什么选X不选Y、权衡了什么）
- challenge: 痛点与挑战（遇到了什么困难、怎么解决的、有什么局限）

输出 JSON: {"questions": [{"question": "...", "topic": "...", "question_type": "implementation", "priority": "P0", "depth": 2}]}
- priority: P0（岗位核心技术）、P1（相关延伸）
- depth: 统一为 2（应用实践）或 3（原理深挖）"""


async def generate_project_questions(
    deep_projects: list[dict],
    jd: str,
    llm: LLMClient,
    covered_directions: list[str] | None = None,
    project_docs: list[dict] | None = None,
) -> list[_ProjectQuestionItem]:
    """生成 3-5 道全项目题

    Args:
        deep_projects: analyze_project_deep() 的返回结果
        jd: 岗位描述
        covered_directions: 已问过的方向列表（去重用）
        project_docs: 匹配到的项目面试文档 [{name, content}]

    Returns:
        3-5 道含 question_type 标记的题目
    """
    if not deep_projects:
        return []

    projects_text = json.dumps(deep_projects, ensure_ascii=False, indent=2)
    input_text = (
        f"项目深度分析：\n{projects_text}\n\n"
        f"岗位描述：{jd}"
    )

    # v0.26: 注入匹配的项目面试文档作为出题参考
    if project_docs:
        docs_text = "\n\n".join(
            f"=== {doc['name']} ===\n{doc['content']}"
            for doc in project_docs
        )
        input_text += (
            f"\n\n【项目面试准备文档】—— 以下是候选人自己准备的该项目技术深挖问答，"
            f"可以参考其中的技术细节出题，但不要原样照搬，要根据岗位要求变通追问角度：\n{docs_text}"
        )

    if covered_directions:
        input_text += (
            f"\n\n已覆盖的方向（请避免重复）：\n"
            + "\n".join(f"- {d}" for d in covered_directions)
        )

    messages = [
        {"role": "system", "content": PROJECT_QUESTION_PROMPT},
        {"role": "user", "content": input_text},
    ]
    try:
        result = await llm.call(messages=messages, response_format=_ProjectQuestionList)
        parsed: _ProjectQuestionList = result  # type: ignore
        items = list(parsed.questions)[:5]
        logger.info(f"生成 {len(items)} 道全项目题")
        return items
    except Exception as e:
        logger.exception("生成全项目题失败")
        return []


# ── 项目文档匹配（v0.26）──

PROJECTS_DIR = Path(__file__).parent.parent / "data" / "projects"


def load_matching_project_docs(resume: str, jd: str = "") -> list[dict]:
    """加载与简历/JD匹配的项目面试文档

    扫描 data/projects/*.md，提取简历中的技术关键词，
    只返回文档内容中包含这些关键词的文档。

    Returns:
        [{name: "项目名", content: "文档全文"}]
    """
    if not PROJECTS_DIR.exists():
        return []

    combined = (resume + " " + jd).lower()
    # 项目专属关键词（避免用 rag/agent/docker 等通用词）
    PROJECT_KEYWORDS = {
        "NL2SQL 智能取数系统": ["nl2sql", "schemarag", "取数", "sql", "多表join", "自然语言"],
        "多 Agent 竞品分析协作系统": ["竞品", "多智能体", "协作", "对比分析"],
        "智能意图分类与路由系统": ["意图分类", "路由", "分发", "意图识别"],
        "政务 RAG 智能问答系统": ["政务", "mineru", "kafka", "bm25", "四路", "bge", "扫描件", "政府"],
    }

    docs = []
    for f in sorted(PROJECTS_DIR.glob("*.md")):
        name = f.stem
        content = f.read_text(encoding="utf-8").lower()
        # 用项目专属关键词匹配
        specific_kws = PROJECT_KEYWORDS.get(name, [])
        hits = [kw for kw in specific_kws if kw in combined]
        # 也检查文件名关键词命中
        name_words = set(name.lower().replace("-", " ").replace("_", " ").split())
        name_hits = [w for w in name_words if len(w) >= 2 and w in combined]
        if hits or len(name_hits) >= 2:
            docs.append({"name": name, "content": content[:6000]})
            logger.info(f"匹配项目文档: {name} (命中: {hits + name_hits[:3]})")

    return docs[:3]


