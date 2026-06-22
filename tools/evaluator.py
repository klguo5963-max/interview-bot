"""评价工具函数 — 单题评价 + 综合评价

纯函数，无类封装。
"""
from typing import Optional

from schema.evaluation import (
    QuestionEvaluation,
    InterviewEvaluation,
    DimensionScore,
)
from tools.llm_client import LLMClient as _LLMClient

# ── Prompt ──

SINGLE_EVAL_PROMPT = """你是一位资深技术面试官，擅长对候选人的回答进行量化评估和改进指导。

请根据【面试题目】和【候选人回答】，进行评分和改进建议。

评分标准（1-5分）：
1分 — 完全偏离方向或基本未作答
2分 — 触及部分要点但核心理解有偏差
3分 — 核心思路基本正确，但缺少场景化意识
4分 — 核心思路正确，有自己的场景化思考
5分 — 核心思路清晰正确，展现出场景化意识和实践经验

请输出 JSON：
{
  "score": 整数(1-5),
  "highlights": "回答亮点",
  "missing_points": "可以补充的方向",
  "improvement": "导师级复盘建议"
}"""

OVERALL_EVAL_PROMPT = """你是一位资深技术面试官，负责对整场面试进行多维度量化评估。

请根据【岗位背景信息】和【面试记录】，生成完整的面试评价报告。

评估维度（0-100分）：
1. 岗位匹配度 — 候选人的能力和经验与岗位要求的匹配程度
2. 技术深度 — 对核心原理、最佳实践和底层机制的掌握程度
3. 沟通与逻辑 — 表达是否条理清晰、逻辑严密
4. 抗压与临场 — 面对追问或未知问题时的应变能力

请输出 JSON：
{
  "overall_score": 0-100,
  "dimensions": [
    {"name": "岗位匹配度", "score": 数值, "summary": "评语"},
    {"name": "技术深度", "score": 数值, "summary": "评语"},
    {"name": "沟通与逻辑", "score": 数值, "summary": "评语"},
    {"name": "抗压与临场", "score": 数值, "summary": "评语"}
  ],
  "qa_evaluations": [
    {"question": "题目", "score": 1-5, "highlights": "...", "missing_points": "...", "improvement": "..."}
  ],
  "final_verdict": "通过/待定/淘汰",
  "salary_fit": "建议薪资匹配度说明",
  "improvement_tips": ["锦囊1", "锦囊2"]
}"""


# ── 工具函数 ──


async def evaluate_single(
    question: str,
    answer: str,
    llm: _LLMClient,
) -> QuestionEvaluation:
    """评价单个题目的回答"""
    input_text = (
        f"面试题目：{question}\n\n"
        f"候选人回答：{answer}"
    )
    messages = [
        {"role": "system", "content": SINGLE_EVAL_PROMPT},
        {"role": "user", "content": input_text},
    ]
    result = await llm.call(messages=messages, response_format=QuestionEvaluation)
    eval_result: QuestionEvaluation = result  # type: ignore
    eval_result.question = question
    return eval_result


async def evaluate_all(
    qa_pairs: list[tuple[str, str, str, str]],
    job_context: str,
    llm: _LLMClient,
) -> InterviewEvaluation:
    """评价整场面试表现

    Args:
        qa_pairs: [(question, answer, follow_up, drill_answer), ...]
        job_context: 岗位背景信息
    """
    interview_log = "\n\n".join(
        _format_round(i, q, a, f, d)
        for i, (q, a, f, d) in enumerate(qa_pairs)
    )
    input_text = (
        f"岗位背景信息：{job_context}\n\n"
        f"面试记录：\n{interview_log}"
    )
    messages = [
        {"role": "system", "content": OVERALL_EVAL_PROMPT},
        {"role": "user", "content": input_text},
    ]
    result = await llm.call(messages=messages, response_format=InterviewEvaluation,
                           max_tokens=4096)
    return result  # type: ignore


def _format_round(
    idx: int, question: str, answer: str,
    follow_up: str, drill_answer: str,
) -> str:
    """格式化一轮问答记录"""
    parts = [f"题目{idx+1}：{question}", f"回答{idx+1}：{answer}"]
    if follow_up:
        parts.append(f"追问：{follow_up}")
        parts.append(f"追问回答：{drill_answer}")
    return "\n".join(parts)
