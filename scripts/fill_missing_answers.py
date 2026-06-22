"""批量补填题库中缺失的答案 — 一次运行，覆盖所有类目"""
import json, asyncio
from pathlib import Path

from tools.llm_client import LLMClient
from tools.question_bank import load_bank, save_bank

config = json.loads(Path("config/config.json").read_text())
client = LLMClient(config["base_url"], config["api_key"], config["default_model"])

FILL_PROMPT = """你是资深AI技术面试官，为以下面试题写口语化参考答案。
要求：口语化、有取舍有决策依据、有数据、控制300字以内。
题目：{question}
只需输出答案文本，不要加任何前缀。"""


async def fill_one(question: str) -> str | None:
    messages = [
        {"role": "system", "content": "你是资深AI技术面试官。"},
        {"role": "user", "content": FILL_PROMPT.format(question=question)},
    ]
    try:
        result = await client.call(messages=messages)
        return result.strip() if isinstance(result, str) else str(result)
    except Exception as e:
        print(f"  ❌ 失败: {e}")
        return None


async def main():
    bank = load_bank()
    no_answer = [q for q in bank if not q.get("answer", "").strip()]
    
    if not no_answer:
        print("✅ 所有题目都已有答案！")
        return
    
    print(f"📦 共 {len(no_answer)} 题缺失答案:\n")
    updated = 0
    for i, q in enumerate(no_answer):
        print(f"[{i+1}/{len(no_answer)}] {q['question'][:60]}...")
        ans = await fill_one(q["question"])
        if ans:
            q["answer"] = ans
            updated += 1
            print(f"  ✅ {len(ans)}字")
    
    if updated:
        save_bank(bank)
    print(f"\n🎉 完成: {updated}/{len(no_answer)} 题已补填")


if __name__ == "__main__":
    asyncio.run(main())
