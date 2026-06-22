#!python3.11
"""AI 面试助手 — 服务入口"""
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

if __name__ == "__main__":
    import uvicorn
    print("🎯 AI 面试助手 → http://localhost:8000")
    uvicorn.run("api.app:app", host="0.0.0.0", port=8000, reload=True)
