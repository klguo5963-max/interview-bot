"""面试存档 — 将面试记录写入 data/ 目录 JSON 文件"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from schema.session import InterviewSession

logger = logging.getLogger(__name__)


async def archive_interview(session: InterviewSession, data_dir: str = "data") -> Optional[str]:
    """将面试记录写入 data/ 目录（按 mode 分目录）

    Args:
        session: 已完成面试的 InterviewSession 对象
        data_dir: 存档目录（默认为 data/）

    Returns:
        存档文件名（不含路径），写入失败返回 None
    """
    if not session.rounds:
        logger.warning("面试无记录，跳过存档")
        return None

    now = datetime.now()
    ts = now.strftime("%Y-%m-%d-%H%M")
    short_id = id(session) % 1000000
    filename = f"{ts}-{short_id:06d}.json"

    mode = getattr(session, 'mode', 'jd') or 'jd'
    dir_path = Path(data_dir) / mode
    dir_path.mkdir(parents=True, exist_ok=True)
    filepath = dir_path / filename

    # 构建存档数据
    rounds_data = []
    for r in session.rounds:
        round_entry = {
            "question": r.question.model_dump() if r.question else None,
            "user_answer": r.answer,
            "reference_answer": r.reference_answer,  # v0.23: 参考答案
            "follow_ups": r.follow_ups or [],
            "drill_answers": r.drill_answers or [],
            "evaluation": r.evaluation.model_dump() if r.evaluation else None,
        }
        rounds_data.append(round_entry)

    record = {
        "id": filename.replace(".json", ""),
        "mode": mode,
        "date": now.strftime("%Y-%m-%d %H:%M"),
        "config": {
            "resume": session.resume[:100] if session.resume else "",
            "jd": session.jd[:100] if session.jd else "",
            "num_questions": session.num_questions,
        },
        "num_questions": len(session.rounds),
        "rounds": rounds_data,
        "report": session.final_report.model_dump() if session.final_report else None,
    }

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
        logger.info(f"面试已存档: {filename}")
        return filename.replace(".json", "")
    except Exception as e:
        logger.error(f"存档写入失败: {e}")
        return None
