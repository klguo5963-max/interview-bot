"""Evaluator — 面试评价智能体

支持单题评价和整体面试评价。使用 requests 直连 API。
"""
from typing import Optional

from agent.base import BaseAgent
from schema.config import SystemConfig
from schema.evaluation import QuestionEvaluation, InterviewEvaluation
from tools.llm_client import LLMClient

SINGLE_EVAL_PROMPT = """你是一位资深技术面试官，擅长对候选人的回答进行量化评估和改进指导。

请根据【面试题目】和【候选人回答】，进行评分和改进建议。

⚠️ 核心评分原则：考察"核心思路是否正确 + 是否有场景化意识"，而非按清单机械扣分。
一段简洁但切中要害的回答，应当获得高分。

评分标准（1-5分）：
1分 — 完全偏离方向或基本未作答
2分 — 触及部分要点但核心理解有偏差
3分 — 核心思路基本正确，但缺少场景化意识或关键环节的关联论述
4分 — 核心思路正确，有自己的场景化思考，整体方向对路
5分 — 核心思路清晰正确，展现出场景化意识和实践经验，即便未列出所有技术细节

请输出 JSON 格式：
{
  "score": 整数(1-5),
  "highlights": "回答亮点（指出哪些核心思路正确）",
  "missing_points": "可以补充的方向（语气是"锦上添花"而非"扣分项"）",
  "improvement": "导师级复盘建议（具体可执行的改进方向）"
}"""

OVERALL_EVAL_PROMPT = """你是一位资深技术面试官，负责对整场面试进行多维度量化评估。

请根据【岗位背景信息】和【面试记录（题目+回答）】，生成完整的面试评价报告。

评估维度（0-100分）：
1. 岗位匹配度 — 候选人的能力和经验与岗位要求的匹配程度
2. 技术深度 — 对核心原理、最佳实践和底层机制的掌握程度
3. 沟通与逻辑 — 表达是否条理清晰、逻辑严密，是否遵循STAR原则
4. 抗压与临场 — 面对追问或未知问题时的应变能力

请输出 JSON 格式：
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
  "improvement_tips": ["锦囊1", "锦囊2", "锦囊3"]
}"""


class Evaluator(BaseAgent):
    """面试评价智能体"""

    def __init__(self, config: SystemConfig, llm: Optional[LLMClient] = None):
        super().__init__(config, llm)

    async def evaluate_single(self, question: str,
                              answer: str) -> QuestionEvaluation:
        """评价单个题目的回答"""
        input_text = (
            f"面试题目：{question}\n\n"
            f"候选人回答：{answer}"
        )
        messages = [
            {"role": "system", "content": SINGLE_EVAL_PROMPT},
            {"role": "user", "content": input_text},
        ]
        result = await self.llm.call(
            messages=messages,
            response_format=QuestionEvaluation,
        )
        eval_result: QuestionEvaluation = result  # type: ignore
        eval_result.question = question
        return eval_result

    async def evaluate_all(
        self,
        qa_pairs: list[tuple[str, str]],
        job_context: str = "",
    ) -> InterviewEvaluation:
        """评价整场面试表现"""
        interview_log = "\n\n".join(
            f"题目{i+1}：{q}\n回答{i+1}：{a}"
            for i, (q, a) in enumerate(qa_pairs)
        )
        input_text = (
            f"岗位背景信息：{job_context}\n\n"
            f"面试记录：\n{interview_log}"
        )
        messages = [
            {"role": "system", "content": OVERALL_EVAL_PROMPT},
            {"role": "user", "content": input_text},
        ]
        result = await self.llm.call(
            messages=messages,
            response_format=InterviewEvaluation,
        )
        return result  # type: ignore
