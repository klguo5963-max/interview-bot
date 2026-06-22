"""第四轮 — 补齐所有类目到 50+"""
import asyncio, json, time, hashlib, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from tools.llm_client import LLMClient

DATA_DIR = Path(__file__).parent.parent / "data"
LOG_PATH = Path(__file__).parent.parent / "logs" / "gen_questions.log"

with open(Path(__file__).parent.parent / "config" / "config.json") as f: cfg = json.load(f)
LLM = LLMClient(cfg["base_url"], cfg["api_key"], cfg["default_model"])

def log(msg):
    print(msg, flush=True)
    with open(LOG_PATH, "a") as lf: lf.write(msg + "\n")

async def gen_one(cat, tech, depth):
    prompt = f"""为「{cat}」类目生成一道{depth}深度的面试题，覆盖「{tech}」技术点。
输出JSON: {{"question":"...","answer":"...","depth":"{depth}","topic":"{tech}"}}
题目40-100字中文，答案150-300字口语化有数据有对比。只输出JSON。"""
    msgs = [{"role": "user", "content": prompt}]
    result = await LLM.call(msgs, temperature=0.7)
    m = re.search(r'\{[^}]+\}', result)
    if m:
        try: return json.loads(m.group(0))
        except: return None
    return None

def save(bank):
    with open(DATA_DIR / "questions.json", "w") as f:
        json.dump(bank, f, ensure_ascii=False, indent=2)

async def main():
    with open(DATA_DIR / "questions.json") as f: bank = json.load(f)
    ex = {q['question'].strip() for q in bank}

    plan = [
        ("模型评估","BLEU","L2"),("模型评估","ROUGE","L2"),("模型评估","MMLU","L2"),
        ("模型评估","GSM8K","L2"),("模型评估","HumanEval","L2"),("模型评估","perplexity","L2"),
        ("模型评估","红队测试","L3"),("模型评估","评估指标体系","L3"),("模型评估","LLM-as-judge","L3"),
        ("模型评估","对抗测试","L2"),
        ("提示交互","zero-shot","L2"),("提示交互","角色扮演","L2"),
        ("提示交互","提示注入","L2"),("提示交互","jailbreak","L3"),
        ("提示交互","自动提示生成","L3"),("提示交互","上下文窗口","L2"),("提示交互","长文本提示","L2"),
        ("方案设计","系统架构","L2"),("方案设计","高并发","L3"),("方案设计","微服务","L2"),
        ("方案设计","容灾","L2"),("方案设计","API设计","L2"),("方案设计","数据库设计","L2"),
        ("训练与优化","loss spike","L2"),("训练与优化","正则化","L2"),("训练与优化","学习率调度","L2"),
        ("训练与优化","ZeRO优化","L2"),("训练与优化","检查点","L2"),
        ("语言模型基础","BPE","L2"),("语言模型基础","WordPiece","L2"),("语言模型基础","NSP","L2"),
        ("语言模型基础","自回归","L2"),("语言模型基础","n-gram","L2"),
        ("RAG与知识检索","Hybrid","L2"),("RAG与知识检索","知识库","L2"),("RAG与知识检索","BM25","L2"),
        ("工具与中间件","LangChain","L2"),("工具与中间件","LlamaIndex","L2"),("工具与中间件","Ollama","L2"),
        ("微调与对齐","SFT","L2"),("微调与对齐","DPO","L2"),
        ("推理与部署","量化","L2"),("推理与部署","部署","L2"),
        ("Agent智能体","规划","L2"),("Agent智能体","ReAct","L2"),
    ]

    with open(LOG_PATH, "w") as lf: lf.write("")
    t = 0
    for i,(cat,tech,d) in enumerate(plan):
        log(f"[{i+1}/{len(plan)}] {cat}/{tech}")
        try:
            q = await gen_one(cat,tech,d)
            if q and q.get('question'):
                q['id'] = hashlib.md5((q['question']+str(time.time())).encode()).hexdigest()[:8]
                q['category']=cat; q['source']='llm_gen'; q['date']='2026-06-08'; q['priority']='P1'
                if q['question'].strip() not in ex:
                    bank.append(q); ex.add(q['question'].strip()); t+=1
                    log(f"  OK [{q['id'][:6]}]")
                else: log("  DUP")
            else: log("  FAIL")
        except Exception as e: log(f"  ERR: {e}")
        if (i+1)%5==0: save(bank); log(f"  [saved {len(bank)}]")
        await asyncio.sleep(1)
    save(bank)
    log(f"\nDone: +{t}, total {len(bank)}")

if __name__ == "__main__":
    asyncio.run(main())
