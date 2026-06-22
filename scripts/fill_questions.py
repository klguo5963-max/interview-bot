"""v0.25 批量补题 — 补齐薄弱类目到 50+ 题"""
import json, time, hashlib, re, sys, asyncio
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from tools.llm_client import LLMClient

DATA = Path(__file__).parent.parent / "data"
LOG_PATH = Path(__file__).parent.parent / "logs" / "fill_questions.log"

with open(Path(__file__).parent.parent / "config" / "config.json") as f:
    cfg = json.load(f)
LLM = LLMClient(cfg["base_url"], cfg["api_key"], cfg["default_model"], max_tokens=2000)

BATCH_SIZE = 5

def log(msg):
    print(msg, flush=True)
    with open(LOG_PATH, "a") as lf:
        lf.write(msg + "\n")

def dedup_check(question_text, existing_set):
    """归一化后查重"""
    norm = re.sub(r'\s+', '', question_text).strip()
    return norm not in existing_set

async def gen_batch(category, count, existing_questions_set):
    """一次生成 batch_size 道题"""
    prompt = f"""你是AI面试题出题专家。为「{category}」类目生成{count}道面试题。
要求：
- 每题覆盖该类目下不同知识点，避免重复
- question: 40-100字中文面试题
- answer: 150-300字中文参考答案，口语化，有数据对比，讲原理
- depth: L1(基础概念)/L2(原理理解)/L3(工程实践)选一个
- priority: P1(高频必考)/P2(进阶拔高)选一个

输出纯JSON数组，不要markdown包裹：
[{{"question":"...","answer":"...","depth":"L2","topic":"具体技术点","priority":"P1"}},...]"""

    msgs = [{"role": "user", "content": prompt}]
    result = await LLM.call(msgs, temperature=0.7)

    # 提取 JSON 数组
    json_match = re.search(r'\[[\s\S]*\]', result)
    if not json_match:
        log(f"  ⚠️ 无法从返回中提取JSON数组")
        return []

    try:
        items = json.loads(json_match.group(0))
    except json.JSONDecodeError:
        log(f"  ⚠️ JSON解析失败")
        return []

    if not isinstance(items, list):
        log(f"  ⚠️ 返回不是数组: {type(items)}")
        return []

    return items

def save_bank(bank):
    with open(DATA / "questions.json", "w", encoding="utf-8") as f:
        json.dump(bank, f, ensure_ascii=False, indent=2)

async def main():
    with open(DATA / "questions.json", encoding="utf-8") as f:
        bank = json.load(f)

    existing = {re.sub(r'\s+', '', q['question']).strip() for q in bank}
    new_count = 0

    # 类目缺口（按优先级排）
    gaps = [
        ("模型评估", 36),
        ("提示交互", 31),
        ("训练与优化", 30),
        ("语言模型基础", 19),
        ("方案设计", 18),
        ("Python面试题", 15),
        ("微调与对齐", 13),
        ("RAG与知识检索", 13),
        ("工具与中间件", 10),
        ("推理与部署", 9),
        ("Agent智能体", 7),
    ]

    with open(LOG_PATH, "w") as lf: lf.write("")

    for cat, need in gaps:
        log(f"\n{'='*50}")
        log(f"📝 {cat}: 需要 +{need} 题")
        remaining = need

        while remaining > 0:
            batch_n = min(BATCH_SIZE, remaining)
            log(f"  生成 {batch_n} 题...")

            try:
                items = await gen_batch(cat, batch_n, existing)
            except Exception as e:
                log(f"  ❌ API错误: {e}")
                await asyncio.sleep(2)
                continue

            added = 0
            for item in items:
                if not item.get('question') or not item.get('answer'):
                    continue
                q_text = item['question'].strip()
                if not dedup_check(q_text, existing):
                    log(f"  ⏭️ 重复跳过: {q_text[:50]}...")
                    continue

                item['id'] = hashlib.md5((q_text + str(time.time())).encode()).hexdigest()[:8]
                item['category'] = cat
                item['source'] = 'llm_gen'
                item['date'] = '2026-06-09'
                if 'topic' not in item:
                    item['topic'] = cat
                if 'depth' not in item:
                    item['depth'] = 'L2'
                if 'priority' not in item:
                    item['priority'] = 'P1'

                bank.append(item)
                existing.add(re.sub(r'\s+', '', q_text).strip())
                new_count += 1
                added += 1

            remaining -= BATCH_SIZE
            save_bank(bank)
            log(f"  ✅ 本批 +{added} | 累计 +{new_count} | 题库 {len(bank)}")
            await asyncio.sleep(1)

    save_bank(bank)
    log(f"\n🎉 完成！新增 {new_count} 题，题库总数 {len(bank)}")

if __name__ == "__main__":
    asyncio.run(main())
