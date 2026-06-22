"""QuestionGenerator — 根据简历+JD 出题

使用 requests 直连 API（不依赖 openai SDK），支持结构化输出。
"""
from typing import Optional

from pydantic import BaseModel

from agent.base import BaseAgent
from schema.config import SystemConfig
from schema.question import QuestionItem, QuestionList
from tools.llm_client import LLMClient

QUESTION_PROMPT = """你是一位资深技术面试官，擅长根据岗位要求和技术知识点出题。

请根据给定的【背景信息】和【知识点清单】，生成若干道面试题。

要求：
1. 每道题包含「问题」和「参考答案」两部分
2. 题目要有层次：基础题考察概念理解，进阶题考察原理和最佳实践
3. 参考答案应准确、简洁，直击要点
4. 题目数量为3-5道，覆盖给定的知识点
5. 用中文出题和回答，口语化表达，搭配专业名词
6. 题目和参考答案都不要出现代码，用文字描述即可
7. 参考回答要像面试中口头叙述一样自然，而非书面文档
8. 输出格式：{"questions": [{"question": "...", "answer": "..."}]}"""


class QuestionGenerator(BaseAgent):
    """根据简历+JD 生成面试题"""

    def __init__(self, config: SystemConfig, llm: Optional[LLMClient] = None):
        super().__init__(config, llm)

    async def run(self, background: str,
                  knowledge_points: list[str]) -> QuestionList:
        input_text = (
            f"背景信息：{background}\n\n"
            f"知识点清单：{'、'.join(knowledge_points)}"
        )
        messages = [
            {"role": "system", "content": QUESTION_PROMPT},
            {"role": "user", "content": input_text},
        ]
        result = await self.llm.call(
            messages=messages,
            response_format=QuestionList,
        )
        return result  # type: ignore
