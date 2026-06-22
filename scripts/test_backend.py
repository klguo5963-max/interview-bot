#!python3.11
"""v0.1 后端验证 — 直接调工具函数，不依赖 SSE 连接"""
import json
import sys
import time

from tools.llm_client import LLMClient
from tools.questions import extract_topics, generate_questions
from tools.evaluator import evaluate_single, evaluate_all
from schema.config import SystemConfig

SAMPLE_RESUME = "3年Python后端开发，熟悉Django、FastAPI、Redis、PostgreSQL、Docker，参与过电商和支付系统"
SAMPLE_JD = "招聘中级Python后端开发，要求熟悉并发编程、Django ORM优化、RESTful API设计、Redis缓存策略"


def main():
    print("=" * 50)
    print("AI 面试助手 v0.1 — 后端链路验证")
    print("=" * 50)

    # 加载配置
    config = SystemConfig(**json.load(open("config/config.json")))
    llm = LLMClient(config.base_url, config.api_key, config.default_model)
    print(f"  模型: {config.default_model}")
    print(f"  端点: {config.base_url}")

    # 1. 提取知识点
    print("\n[1] 提取知识点")
    topics = None
    try:
        topics = asyncio_run(extract_topics(SAMPLE_RESUME, SAMPLE_JD, llm))
        print(f"  ✅ {topics}")
    except Exception as e:
        print(f"  ❌ {e}")
        return 1

    # 2. 生成题目
    print("\n[2] 生成面试题")
    try:
        questions = asyncio_run(
            generate_questions(SAMPLE_RESUME, SAMPLE_JD, topics, llm, 1)
        )
        q = questions[0]
        print(f"  ✅ 题目: {q.question[:80]}...")
        print(f"     参考答案: {q.answer[:80]}...")
    except Exception as e:
        print(f"  ❌ {e}")
        return 1

    # 3. 模拟回答
    print("\n[3] 模拟回答 + 评价")
    mock_answer = (
        "Python并发：threading适合IO密集型（文件读写、网络请求），"
        "multiprocessing适合CPU密集型（计算任务），asyncio适合高并发IO。"
        "GIL限制多线程在CPU密集型任务上的效率，所以用多进程绕过。"
    )

    try:
        eval_result = asyncio_run(
            evaluate_single(q.question, mock_answer, llm)
        )
        print(f"  ✅ 评分: {eval_result.score}/5")
        print(f"     亮点: {eval_result.highlights[:60]}...")
        print(f"     改进: {eval_result.improvement[:60]}...")
    except Exception as e:
        print(f"  ❌ {e}")
        return 1

    # 4. 综合评价
    print("\n[4] 综合评价报告")
    try:
        report = asyncio_run(evaluate_all(
            qa_pairs=[(q.question, mock_answer, "", "")],
            job_context=f"岗位：{SAMPLE_JD}\n简历：{SAMPLE_RESUME}",
            llm=llm,
        ))
        print(f"  ✅ 综合评分: {report.overall_score}/100")
        print(f"     终期判决: {report.final_verdict}")
        for d in report.dimensions:
            print(f"     {d.name}: {d.score}分 — {d.summary[:40]}")
        print(f"     通关锦囊: {report.improvement_tips}")
    except Exception as e:
        print(f"  ❌ {e}")
        return 1

    print(f"\n  🎯 v0.1 后端全链路通过!")
    return 0


def asyncio_run(coro):
    import asyncio
    return asyncio.run(coro)


if __name__ == "__main__":
    sys.exit(main())
