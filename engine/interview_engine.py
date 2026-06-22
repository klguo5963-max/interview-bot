"""面试流程编排引擎

组合 QuestionGenerator、Evaluator，模拟完整面试环节。
状态流转：idle → ready → in_progress → finished

遵循 Harness 工程：
- 第9章 确定性工程：结构化输出 + 纠错回路 + 前置守卫
- 第16章 状态管理：清晰的状态机
"""
import logging
from typing import Optional

from schema.config import SystemConfig
from schema.interview import (
    InterviewConfig,
    InterviewRound,
    InterviewState,
    InterviewStatus,
    DrillDownRound,
)
from schema.question import QuestionItem
from schema.evaluation import QuestionEvaluation, InterviewEvaluation
from schema.follow_up import FollowUpDecision
from agent.question_generator import QuestionGenerator
from agent.evaluator import Evaluator
from tools.llm_client import LLMClient

logger = logging.getLogger(__name__)

# ── Prompt 模板 ──

TOPIC_EXTRACT_PROMPT = """你是一位技术招聘专家，擅长从简历和岗位描述中提取面试需要考察的知识点。

请根据【简历】和【岗位描述】，列出待考察的技术知识点清单。
要求：
1. 每个知识点必须严格来自【岗位描述】中明确列出的技术要求和职责方向
2. 优先提取岗位的核心技术领域，而非通用基础设施
3. 如果岗位描述中提及了具体技术组件（如MySQL、Redis），只提取与岗位核心技术方向相关的部分
4. 输出3-6个知识点即可，确保每个都是该岗位真正需要深入考察的方向
5. 用中文输出，每行一个知识点"""

FOLLOW_UP_PROMPT = """你是一位资深技术面试官，正在对候选人进行追问。
请根据【面试题目】和【候选人回答】，判断是否需要追问。

追问原则：
- 如果候选人回答"不知道"、"不会"、空白或表示完全不理解 → 不需要追问，直接跳过
- 如果回答完整深入，涵盖了核心原理和最佳实践 → 不需要追问
- 如果回答触及了核心技术但不够深入，或存在可以深挖的点 → 生成1道追问
- 追问应该层层递进，考察候选人的深度理解
- 最多只能追问1次

请输出 JSON：
{"needs_follow_up": true/false, "question": "追问问题文本（无需追问时留空）"}"""


class InterviewEngine:
    """面试流程编排引擎"""

    def __init__(self, config: SystemConfig, llm: Optional[LLMClient] = None):
        self._config = config
        self._llm = llm

        self._question_generator = QuestionGenerator(config, llm)
        self._evaluator = Evaluator(config, llm)

        self._state = InterviewState()
        self._awaiting_drill_down = False

    # ── 状态查询 ──

    @property
    def state(self) -> InterviewState:
        return self._state

    @property
    def current_round(self) -> Optional[InterviewRound]:
        idx = self._state.current_round_index
        if 0 <= idx < len(self._state.rounds):
            return self._state.rounds[idx]
        return None

    # ── 流程方法 ──

    async def setup(self, resume: str, jd: str, **kwargs):
        """初始化配置，构建 question_pool"""
        self._state = InterviewState(
            config=InterviewConfig(resume=resume, jd=jd, **kwargs),
            status=InterviewStatus.ready,
        )

        # 1. 从简历和JD中提取知识点
        topics = await self._extract_topics(resume, jd)
        num_needed = self._state.config.num_questions

        # 2. 用 QuestionGenerator 生成题目
        gen_result = await self._question_generator.run(
            background=f"简历：{resume}\n岗位描述：{jd}",
            knowledge_points=topics,
        )
        questions: list[QuestionItem] = list(gen_result.questions)

        # 3. 取前 num_questions 道题
        self._state.question_pool = questions[:num_needed]
        self._state.status = InterviewStatus.ready

    async def ask(self) -> str:
        """返回下一道题目"""
        next_idx = self._state.current_round_index + 1
        if next_idx >= len(self._state.question_pool):
            raise RuntimeError("所有题目已问完，请调用 finish() 结束面试")

        question_item = self._state.question_pool[next_idx]
        round_entry = InterviewRound(question=question_item)
        self._state.rounds.append(round_entry)
        self._state.current_round_index = next_idx
        self._state.status = InterviewStatus.in_progress
        self._awaiting_drill_down = False

        return question_item.question

    async def answer(self, text: str):
        """保存用户回答"""
        current = self.current_round
        if current is None:
            raise RuntimeError("当前没有进行中的题目，请先调用 ask()")

        if self._awaiting_drill_down:
            if current.drill_down:
                current.drill_down.answer = text
            self._awaiting_drill_down = False
        else:
            current.answer = text

    async def follow_up(self) -> Optional[str]:
        """根据回答生成追问"""
        current = self.current_round
        if current is None:
            return None

        # 前置守卫：空回答或明显"不知道"时跳过追问
        answer_text = current.answer.strip()
        if not answer_text:
            return None
        ignorance_keywords = ("不知道", "不会", "不了解", "没学过",
                              "不懂", "不清楚", "没接触过", "没做过")
        if any(kw in answer_text for kw in ignorance_keywords):
            return None

        input_text = (
            f"面试题目：{current.question.question}\n\n"
            f"候选人回答：{answer_text}"
        )
        messages = [
            {"role": "system", "content": FOLLOW_UP_PROMPT},
            {"role": "user", "content": input_text},
        ]

        try:
            result = await self._llm.call(
                messages=messages,
                response_format=FollowUpDecision,
            )
            decision: FollowUpDecision = result  # type: ignore
        except Exception as e:
            logger.warning(f"追问判断失败: {e}")
            return None

        if decision.needs_follow_up and decision.question:
            current.drill_down = DrillDownRound(question=decision.question)
            self._awaiting_drill_down = True
            return decision.question

        return None

    async def skip_follow_up(self):
        self._awaiting_drill_down = False

    async def evaluate_round(self) -> QuestionEvaluation:
        """评价当前轮次（含追问）"""
        current = self.current_round
        if current is None:
            raise RuntimeError("当前没有进行中的题目")

        full_answer = current.answer
        if current.drill_down and current.drill_down.answer:
            full_answer += (
                f"\n\n[追问] {current.drill_down.question}\n"
                f"[回答] {current.drill_down.answer}"
            )

        eval_result = await self._evaluator.evaluate_single(
            question=current.question.question,
            answer=full_answer,
        )
        current.evaluation = eval_result
        return eval_result

    async def finish(self) -> InterviewEvaluation:
        """整体评价，结束面试"""
        qa_pairs = []
        for r in self._state.rounds:
            answer_text = r.answer
            if r.drill_down and r.drill_down.answer:
                answer_text += (
                    f"\n[追问] {r.drill_down.question}\n"
                    f"[回答] {r.drill_down.answer}"
                )
            qa_pairs.append((r.question.question, answer_text))

        job_context = (
            f"岗位描述：{self._state.config.jd}\n"
            f"简历：{self._state.config.resume}"
        )

        eval_result = await self._evaluator.evaluate_all(
            qa_pairs=qa_pairs,
            job_context=job_context,
        )

        self._state.final_evaluation = eval_result
        self._state.status = InterviewStatus.finished

        return eval_result

    # ── 内部方法 ──

    async def _extract_topics(self, resume: str, jd: str) -> list[str]:
        """提取技术知识点"""
        input_text = f"简历：{resume}\n\n岗位描述：{jd}"
        messages = [
            {"role": "system", "content": TOPIC_EXTRACT_PROMPT},
            {"role": "user", "content": input_text},
        ]
        result = await self._llm.call(messages=messages)
        topics = [
            line.strip().lstrip("0123456789.、- ")
            for line in str(result).strip().split("\n")
            if line.strip()
        ]
        return topics
