#!python3.11
"""处理超大 PDF — 不用 response_format，直接取 JSON 文本"""
import asyncio, json, re, sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from tools.llm_client import LLMClient
from tools.question_bank import import_parsed, load_bank
from schema.config import SystemConfig

PARSE_PROMPT = """你是一名面试题库整理专家。请从以下文本中提取出所有面试题目。

要求：
1. 识别出完整的面试问题（问句形式）
2. 每道题标注知识点标签
3. 输出纯 JSON 数组，不要多余文字
4. 格式: [{"question": "...", "answer": "...", "topic": "..."}]
5. 找不到面试题就输出 []"""


async def main():
    file = Path("/mnt/d/ai/第17周：大模型部署与项目部署(1)/文档/NLP&大模型-知识点和面试题-2604版本.pdf")
    if not file.exists():
        print(f"❌ 文件不存在: {file}")
        return

    config = SystemConfig(**json.loads((ROOT / "config/config.json").read_text()))
    llm = LLMClient(config.base_url, config.api_key, config.default_model)

    # 解析
    print(f"📄 解析: {file.name} ...")
    import fitz
    doc = fitz.open(str(file))
    text = "\n\n".join(p.get_text().strip() for p in doc if p.get_text().strip())
    doc.close()
    print(f"   共 {len(text)} chars")

    # 按 3000 字符拆
    chunks = [text[i:i+3000] for i in range(0, len(text), 3000)]
    print(f"   拆 {len(chunks)} 块\n")

    total = 0
    for i, chunk in enumerate(chunks, 1):
        try:
            # 不用 response_format，直接要 JSON 文本
            messages = [
                {"role": "system", "content": PARSE_PROMPT},
                {"role": "user", "content": f"文本内容：\n\n{chunk}"},
            ]
            raw = await llm.call(messages=messages)

            # 从文本中提取 JSON 数组
            m = re.search(r"\[.*\]", raw, re.DOTALL)
            if m:
                items = json.loads(m.group(0))
                if not isinstance(items, list):
                    items = []
            else:
                items = []

            valid = [
                {"question": q["question"].strip(), "answer": q.get("answer", "").strip(), "topic": q.get("topic", "").strip()}
                for q in items if isinstance(q, dict) and q.get("question", "").strip()
            ]
            if valid:
                n = import_parsed(valid)
                total += n
                print(f"  [{i}/{len(chunks)}] ✅ {n} 道")
            else:
                print(f"  [{i}/{len(chunks)}] ⏭️")
        except Exception as e:
            print(f"  [{i}/{len(chunks)}] ❌ {e}")

    bank = load_bank()
    print(f"\n📊 完成! 导入 {total} 道, 题库现有 {len(bank)} 道")


if __name__ == "__main__":
    asyncio.run(main())
