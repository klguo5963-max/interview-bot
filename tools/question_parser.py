"""从纯文本中提取面试题目 — LLM 解析

输入一段文本（如 PDF/DOCX/TXT 提取的内容），
调用 LLM 提取其中的面试题目（问题+参考答案+知识点标签）。

纯函数，不依赖 LLM 以外的网络调用。
"""
import logging

from pydantic import BaseModel

from tools.llm_client import LLMClient

logger = logging.getLogger(__name__)

MAX_TEXT_LENGTH = 8000

# ── Prompt ──

PARSE_PROMPT = """你是一名面试题库整理专家。

请从以下文本中提取出所有面试题目，每条应包含「问题」和「参考答案」两部分。
如果原文中没有明确的答案，可以只提取问题部分（answer 留空）。

要求：
1. 识别出完整的面试问题（问句形式），而非普通陈述
2. 每题尽量附上对应的参考答案（如果原文有的话）
3. 为每题推测一个知识点标签（如 Python、Django、算法、系统设计）
4. 输出格式：{"questions": [{"question": "...", "answer": "...", "topic": "..."}]}
5. answer 和 topic 是可选的，如果没有可以留空字符串
6. 如果文本中找不到任何面试题，返回 {"questions": []}
"""


# ── 数据模型 ──


class ParsedQuestion(BaseModel):
    question: str
    answer: str = ""
    topic: str = ""


class ParsedQuestionList(BaseModel):
    questions: list[ParsedQuestion]


# ── 核心函数 ──


async def parse_text_to_questions(text: str, llm: LLMClient) -> list[dict]:
    """从纯文本中提取面试题

    Args:
        text: 纯文本内容
        llm: LLMClient 实例

    Returns:
        [{question, answer, topic}] 列表，每个元素为 dict
    """
    # 截断过长的文本，防止 LLM token 超限
    if len(text) > MAX_TEXT_LENGTH:
        logger.warning(f"文本过长({len(text)} chars)，截断至 {MAX_TEXT_LENGTH}")
        text = text[:MAX_TEXT_LENGTH]

    messages = [
        {"role": "system", "content": PARSE_PROMPT},
        {"role": "user", "content": f"文本内容：\n\n{text}"},
    ]

    try:
        result = await llm.call(
            messages=messages,
            response_format=ParsedQuestionList,
        )
        parsed: ParsedQuestionList = result  # type: ignore
    except Exception as e:
        logger.error(f"LLM 解析题库文本失败: {e}")
        return []

    items = []
    for q in parsed.questions:
        if not q.question.strip():
            continue
        items.append({
            "question": q.question.strip(),
            "answer": q.answer.strip() if q.answer else "",
            "topic": q.topic.strip() if q.topic else "",
        })

    logger.info(f"从文本中解析出 {len(items)} 道题")
    return items
