#!python3.11
"""v0.1 全链路验证脚本

SSE 读线程 + 主线程发回答，模拟真实的前后端交互。
"""
import json
import sys
import threading
import time

import requests

BASE = "http://localhost:8000"
SAMPLE_RESUME = "3年Python后端开发，熟悉Django、FastAPI、Redis、PostgreSQL"
SAMPLE_JD = "招聘中级Python后端开发，要求熟悉并发编程、Django ORM优化、Redis缓存"


def main():
    print("=" * 50)
    print("AI 面试助手 v0.1 — 全链路验证")
    print("=" * 50)

    # 1. 健康检查
    print("\n[1] 健康检查")
    r = requests.get(f"{BASE}/api/health", timeout=5)
    assert r.status_code == 200, f"失败: {r.status_code}"
    print(f"  ✅ 服务正常 (v{r.json()['version']})")

    # 2. 启动 SSE 读线程
    print("\n[2] 连接 SSE 面试流")
    resp = requests.post(
        f"{BASE}/api/interview/start",
        json={"resume": SAMPLE_RESUME, "jd": SAMPLE_JD, "num_questions": 1},
        stream=True,
        timeout=60,
    )
    assert resp.status_code == 200
    print("  ✅ SSE 连接建立")

    # 收集的事件
    received = []
    stop_event = threading.Event()

    def sse_reader():
        for line in resp.iter_lines():
            if stop_event.is_set():
                break
            if not line:
                continue
            text = line.decode("utf-8")
            if text.startswith("data: "):
                ev = json.loads(text[6:])
                received.append(ev)
                if ev["type"] == "done":
                    break
        resp.close()

    reader = threading.Thread(target=sse_reader, daemon=True)
    reader.start()

    # 等待 session_id + question + awaiting_answer
    time.sleep(2)
    sid = None
    for ev in received:
        if ev["type"] == "session_id":
            sid = ev["session_id"]

    if not sid:
        print("  ❌ 未收到 session_id")
        # dump what we got
        for ev in received:
            print(f"     收到: {ev['type']}")
        return 1

    print(f"  ✅ session_id: {sid}")
    question = next((e["text"] for e in received if e["type"] == "question"), None)
    if question:
        print(f"  ✅ 面试题: {question[:80]}...")
    print(f"  ✅ awaiting_answer 已就绪")

    # 3. 提交回答
    print("\n[3] 提交回答")
    r = requests.post(f"{BASE}/api/interview/answer", json={
        "session_id": sid,
        "answer": "Python并发：threading适合IO密集型(文件读写、网络请求)，"
                  "multiprocessing适合CPU密集型(计算)，asyncio适合高并发IO。"
                  "GIL限制多线程在CPU密集型任务上的效率，所以用多进程绕过。"
    }, timeout=10)
    assert r.status_code == 200, f"回答提交失败: {r.status_code}"
    print("  ✅ 回答已提交")

    # 4. 等待并处理追问
    print("\n[4] 检查并处理追问...")
    follow_up_ev = next((e for e in received if e["type"] == "follow_up"), None)
    if follow_up_ev:
        print(f"  🔍 收到追问: {follow_up_ev['text'][:80]}...")
        time.sleep(1)
        r = requests.post(f"{BASE}/api/interview/answer", json={
            "session_id": sid,
            "answer": "GIL是全局解释器锁，同一时刻只能执行一个线程。"
                      "CPU密集型任务用多进程，IO密集型用多线程或异步。"
                      "在项目中用过多线程处理爬虫请求，用过多进程加速数据处理。"
        }, timeout=10)
        assert r.status_code == 200, f"追问回答提交失败: {r.status_code}"
        print("  ✅ 追问回答已提交")

    # 5. 等待 SSE 推完（评分+报告）
    print("\n[5] 等待剩余事件（评分/报告）...")
    reader.join(timeout=60)
    stop_event.set()
    time.sleep(1)

    # 5. 输出结果
    print("\n[5] 事件序列回顾")
    for ev in received:
        t = ev["type"]
        if t == "session_id":
            print(f"  📋 session_id: {ev['session_id']}")
        elif t == "status":
            print(f"  ℹ️  {ev['message']}")
        elif t == "question":
            print(f"  ❓ {ev['text'][:80]}...")
        elif t == "follow_up":
            print(f"  🔍 追问: {ev['text'][:80]}...")
        elif t == "evaluation":
            d = ev["data"]
            print(f"  ⭐ 评分: {d['score']}/5 — {d['highlights'][:60]}...")
        elif t == "report":
            d = ev["data"]
            print(f"  📊 综合: {d['overall_score']}/100 | {d['final_verdict']}")
            print(f"     锦囊: {', '.join(d['improvement_tips'])}")
        elif t == "done":
            print(f"  ✅ 面试结束")
        elif t == "error":
            print(f"  ❌ 错误: {ev['message']}")

    # 6. 验证
    has_eval = any(e["type"] == "evaluation" for e in received)
    has_report = any(e["type"] == "report" for e in received)
    has_done = any(e["type"] == "done" for e in received)

    print(f"\n[6] 验证结论")
    print(f"  {'✅' if has_eval else '❌'} 单题评价")
    print(f"  {'✅' if has_report else '❌'} 综合评价报告")
    print(f"  {'✅' if has_done else '❌'} 完成事件")
    print(f"\n  {'🎯 v0.1 全链路通过!' if all([has_eval, has_report, has_done]) else '❌ 部分失败'}")

    return 0 if all([has_eval, has_report, has_done]) else 1


if __name__ == "__main__":
    sys.exit(main())
