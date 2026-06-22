"""弱点画像管理 — 知识点级掌握度追踪

数据存储在 data/profile.json，格式：
{
  "topics": {
    "Python并发": {"weakness": 4.2, "count": 3, "avg_score": 2.3, "last_seen": "2026-05-31"},
    "Django ORM": {"weakness": 1.5, "count": 2, "avg_score": 4.0, "last_seen": "2026-05-30"}
  }
}

weakness 算法:
  - avg_score = 该 topic 下所有题目的平均分（1-5）
  - weakness = (5 - avg_score) * (1 + 0.15 * min(count, 10))
  - 分数越低 + 出题次数越多 = 弱点分数越高
"""
import json
import logging
from datetime import datetime
from pathlib import Path

from schema.session import RoundRecord

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent / "data"
PROFILE_FILE = DATA_DIR / "profile.json"


# ── 数据操作 ──


def _ensure_profile():
    """确保 profile 文件存在"""
    DATA_DIR.mkdir(exist_ok=True)
    if not PROFILE_FILE.exists():
        with open(PROFILE_FILE, "w", encoding="utf-8") as f:
            json.dump({"topics": {}}, f, ensure_ascii=False, indent=2)


def load_profile() -> dict:
    """加载完整弱点画像

    Returns:
        {"topics": {topic_name: {"weakness": float, "count": int, "avg_score": float, "last_seen": str}}}
    """
    _ensure_profile()
    try:
        with open(PROFILE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return {"topics": {}}


def save_profile(data: dict):
    """保存完整弱点画像"""
    _ensure_profile()
    with open(PROFILE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def update_profile(rounds: list[RoundRecord]):
    """从面试评价数据更新弱点画像

    遍历每一轮的评价，提取 topic + score，更新 profile。

    Args:
        rounds: 面试轮次记录列表（RoundRecord 对象）
    """
    profile = load_profile()
    topics = profile["topics"]
    today = datetime.now().strftime("%Y-%m-%d")

    for r in rounds:
        if not r.question or not r.question.topic:
            continue  # 跳过无 topic 的旧题
        if r.evaluation is None:
            continue

        topic_name = r.question.topic
        score = r.evaluation.score

        if topic_name not in topics:
            topics[topic_name] = {"weakness": 0.0, "count": 0, "avg_score": 0.0, "last_seen": ""}

        info = topics[topic_name]
        # 滚动平均
        old_total = info["avg_score"] * info["count"]
        info["count"] += 1
        info["avg_score"] = round((old_total + score) / info["count"], 2)
        # weakness = (5 - avg_score) * (1 + 0.15 * min(count, 10))
        info["weakness"] = round(
            (5 - info["avg_score"]) * (1 + 0.15 * min(info["count"], 10)),
            2,
        )
        info["last_seen"] = today

    save_profile(profile)
    updated = sum(1 for r in rounds if r.question and r.question.topic and r.evaluation)
    if updated:
        logger.info(f"弱点画像已更新: {updated}/{len(rounds)} 轮")


def get_adaptive_weights(current_topics: list[str]) -> list[tuple[str, float]]:
    """根据弱点画像计算当前知识点的自适应权重

    对于当前面试的知识点列表，按 weakness 从高到低排序。
    弱点越高的知识点排在越前面，出题概率越高。
    新知识点（无历史数据）排在中间，弱点低的知识点排在后面。

    Args:
        current_topics: 当前面试提取的知识点列表

    Returns:
        按弱点降序排列的 (topic, weight) 列表
    """
    profile = load_profile()
    known = profile.get("topics", {})

    scored = []
    for topic in current_topics:
        info = known.get(topic)
        if info and info["count"] > 0:
            weight = info["weakness"]
        else:
            weight = 2.5  # 新知识点给中位权重
        scored.append((topic, weight))

    # 按 weakness 降序
    scored.sort(key=lambda x: -x[1])
    return scored
