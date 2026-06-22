"""FastAPI 应用入口 — SSE 全流式面试接口"""
import json
import logging
import uuid
from datetime import datetime
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi import UploadFile, File
from pydantic import BaseModel
from pathlib import Path
import tempfile

from schema.config import SystemConfig
from schema.session import InterviewSession
from tools.llm_client import LLMClient
from tools.flow import interview_flow

logger = logging.getLogger(__name__)

# ── 全局状态 ──
_app_config: Optional[SystemConfig] = None
_app_llm: Optional[LLMClient] = None
_sessions: dict[str, InterviewSession] = {}


def load_config(path: str = "config/config.json") -> SystemConfig:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return SystemConfig(**data)


# ── 请求/响应模型 ──

class StartRequest(BaseModel):
    resume: str = ""
    jd: str = ""
    num_questions: int = 10
    style: str = "technical"
    difficulty: str = "medium"
    mode: str = "jd"
    category: str = ""


class AnswerRequest(BaseModel):
    session_id: str
    answer: str


# ── 生命周期 ──

@asynccontextmanager
async def lifespan(app: FastAPI):
    global _app_config, _app_llm
    _app_config = load_config()
    _app_llm = LLMClient(
        base_url=_app_config.base_url,
        api_key=_app_config.api_key,
        default_model=_app_config.default_model,
        max_tokens=4096,
        fallback_base_url=_app_config.fallback_base_url,
        fallback_api_key=_app_config.fallback_api_key,
        fallback_model=_app_config.fallback_model,
    )
    logger.info(f"配置已加载，默认模型: {_app_config.default_model}"
                f" | fallback: {_app_config.fallback_model}")
    yield


app = FastAPI(
    title="AI Interview Bot API",
    description="AI 面试助手 — SSE 全流式模拟面试系统",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── 路由 ──

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}


@app.post("/api/interview/start")
async def start_interview(body: StartRequest):
    """创建面试会话并开始 SSE 流

    启动后持续推送事件，直到面试结束或连接断开。
    事件类型: status / topics / question / awaiting_answer /
              follow_up / evaluation / report / error / done
    """
    if body.mode == "jd":
        if not body.resume.strip() or not body.jd.strip():
            raise HTTPException(status_code=400, detail="简历和岗位描述不能为空")
    elif body.mode not in ("full", "jd"):
        raise HTTPException(status_code=400, detail=f"不支持的面试模式: {body.mode}")

    session_id = str(uuid.uuid4())[:8]
    session = InterviewSession(session_id=session_id)
    session.resume = body.resume
    session.jd = body.jd
    session.num_questions = 1 if body.mode == "jd" else body.num_questions
    session.category = body.category if body.mode == "full" else ""
    _sessions[session_id] = session

    async def event_generator():
        try:
            # 先发送 session_id
            yield f"data: {json.dumps({'type':'session_id','session_id':session_id}, ensure_ascii=False)}\n\n"

            async for event in interview_flow(session, _app_llm, mode=body.mode):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        except Exception as e:
            logger.exception("SSE 流异常")
            yield f"data: {json.dumps({'type':'error','message':str(e)}, ensure_ascii=False)}\n\n"
        finally:
            _sessions.pop(session_id, None)
            logger.info(f"会话 {session_id} 已清理")

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/interview/answer")
async def submit_answer(body: AnswerRequest):
    """提交当前题目的回答（用于主问题和追问）"""
    session = _sessions.get(body.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在或已结束")

    if not body.answer.strip():
        raise HTTPException(status_code=400, detail="回答不能为空")

    session.submit_answer(body.answer)
    return {"status": "ok"}


@app.post("/api/interview/stop/{session_id}", summary="停止当前面试")
async def stop_interview(session_id: str):
    """请求停止当前面试（设置停止信号，SSE 流在下一轮结束时正常终止）"""
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在或已结束")

    session.stop_requested = True
    session._answer_event.set()  # 唤醒 generator 使其立即检查 stop_requested
    logger.info(f"收到停止请求: session={session_id}")
    return {"status": "stopping"}


@app.get("/api/interview/resume/{session_id}", summary="恢复中断的面试")
async def resume_interview(session_id: str):
    """从断点恢复面试 SSE 流

    从 data/running/ 加载持久化的 session，跳过已完成轮次继续面试。
    """
    from tools.flow import load_running_session, resume_interview_flow

    # 检查 session 是否还在内存中（可能未断连）
    session = _sessions.get(session_id)
    if session is None:
        # 从磁盘加载
        session = load_running_session(session_id)
        if session is None:
            raise HTTPException(status_code=404, detail="没有找到可恢复的面试会话")

    # 放回内存以便 answer 端点能找到
    _sessions[session_id] = session

    async def event_generator():
        try:
            yield f"data: {json.dumps({'type':'session_id','session_id':session_id}, ensure_ascii=False)}\n\n"
            async for event in resume_interview_flow(session, _app_llm):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.exception("恢复面试 SSE 流异常")
            yield f"data: {json.dumps({'type':'error','message':str(e)}, ensure_ascii=False)}\n\n"
        finally:
            _sessions.pop(session_id, None)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/interview/pending", summary="获取未完成的面试")
async def list_pending():
    """返回 data/running/ 中所有未过期的面试 session_id 列表"""
    from tools.flow import RUNNING_DIR
    import os
    if not RUNNING_DIR.exists():
        return []
    pending = []
    now = datetime.now()
    for f in sorted(RUNNING_DIR.glob("*.json"), reverse=True):
        try:
            mtime = datetime.fromtimestamp(os.path.getmtime(f))
            age_hours = (now - mtime).total_seconds() / 3600
            if age_hours > 24:
                continue  # 跳过超过 24h 的
            with open(f, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            pending.append({
                "session_id": data.get("session_id", f.stem),
                "date": data.get("date", ""),
                "mode": data.get("mode", "jd"),
                "category": data.get("category", ""),
                "current_index": data.get("current_index", -1),
                "num_questions": data.get("num_questions", 0),
                "category_total": 0,  # 下面填充
            })
            # 全维模式补充类目总题数
            if pending[-1]["mode"] == "full" and pending[-1]["category"]:
                from tools.question_bank import get_category_total
                pending[-1]["category_total"] = get_category_total(pending[-1]["category"])
        except Exception:
            continue
    return pending


@app.post("/api/parse-file", summary="解析上传的简历文件（PDF/DOCX）")
async def upload_parse(file: UploadFile = File(...)):
    """上传 PDF 或 DOCX 文件，解析后返回纯文本内容"""
    if file.filename is None:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".pdf", ".docx"):
        raise HTTPException(status_code=400, detail="仅支持 PDF 和 DOCX 文件")

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        from tools.file_parser import parse_file
        text = await parse_file(tmp_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件解析失败: {e}")
    finally:
        import os
        os.unlink(tmp_path)

    if not text.strip():
        raise HTTPException(status_code=400, detail="文件解析后内容为空")

    return {"text": text.strip()}


# ── 历史存档（v0.5）──

DATA_DIR = Path(__file__).parent.parent / "data"

@app.get("/api/history", summary="获取历史面试列表")
async def list_history(mode: Optional[str] = None):
    """返回所有已保存的面试记录列表（按时间倒序），支持 mode 过滤

    Args:
        mode: "jd" 或 "full"，不传返回全部
    """
    if not DATA_DIR.exists():
        return []

    all_records = []

    # 1. 从 mode 子目录读取
    for sub_dir in ["jd", "full"]:
        if mode is not None and mode != sub_dir:
            continue
        dir_path = DATA_DIR / sub_dir
        if not dir_path.exists():
            continue
        for f in sorted(dir_path.glob("*.json"), reverse=True):
            record = _parse_history_file(f)
            if record:
                all_records.append(record)

    # 2. 后向兼容：读取根目录旧记录（无 mode 标记）
    # 通过 report 字段区分：report 为 null 的是全维练习，有报告的是岗位模拟
    for f in sorted(DATA_DIR.glob("*.json"), reverse=True):
        if f.parent != DATA_DIR:
            continue  # 跳过子目录
        # 跳过非历史文件
        if f.name in ("questions.json", "coverage.json", "asked_project.json", "profile.json"):
            continue
        record = _parse_history_file(f)
        if record:
            # 根目录旧记录根据 report 推断 mode
            inferred_mode = "full" if record["report"] is None else "jd"
            record["mode"] = inferred_mode
            if mode is None or mode == inferred_mode:
                all_records.append(record)

    return all_records


def _parse_history_file(f: Path) -> dict | None:
    """解析单份历史存档文件，返回摘要"""
    try:
        with open(f, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as e:
        logger.warning(f"读取历史记录失败 {f.name}: {e}")
        return None
    if not isinstance(data, dict):
        return None  # 跳过非 dict 文件（如 coverage.json）
    report = data.get("report") or {}
    return {
        "id": data.get("id", ""),
        "date": data.get("date", ""),
        "mode": data.get("mode", "jd"),
        "report": data.get("report"),  # 保留原始值，用于推断 mode
        "jd_preview": (data.get("config") or {}).get("jd", "")[:40],
        "num_questions": data.get("num_questions", 0),
        "overall_score": report.get("overall_score", 0) if isinstance(report, dict) else 0,
        "final_verdict": report.get("final_verdict", "") if isinstance(report, dict) else "",
    }


@app.get("/api/history/{record_id}", summary="获取单次面试详情")
async def get_history_detail(record_id: str):
    """返回指定面试的完整记录（在子目录和根目录中查找）"""
    # 优先在子目录中查找
    for sub_dir in ["jd", "full"]:
        filepath = DATA_DIR / sub_dir / f"{record_id}.json"
        if filepath.exists():
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"读取失败: {e}")

    # 后向兼容：在根目录查找
    filepath = DATA_DIR / f"{record_id}.json"
    if filepath.exists():
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"读取失败: {e}")

    raise HTTPException(status_code=404, detail="记录不存在")


# ── 题库（v0.6）──

@app.get("/api/questions", summary="获取题库列表")
async def list_questions():
    """返回题库中所有题目，含知识点分组"""
    from tools.question_bank import load_bank
    bank = load_bank()
    topics_set = set()
    result = []
    for q in bank:
        topics_set.add(q.get("topic", "") or "")
        result.append({
            "id": q["id"],
            "question": q["question"][:80],
            "topic": q.get("topic", ""),
            "source": q.get("source", ""),
            "date": q.get("date", ""),
        })
    return {
        "total": len(result),
        "topics": sorted(t for t in topics_set if t),
        "questions": result,
    }


@app.get("/api/categories", summary="获取所有类目（含进度）")
async def list_categories():
    """返回 11 个新类目列表，每题数 + 覆盖度"""
    from tools.question_bank import load_bank, _load_coverage
    from tools.knowledge_tree import CATEGORIES, categorize

    bank = load_bank()
    coverage = _load_coverage()
    stats = coverage.get("question_stats", {})

    # 按类目汇总
    cat_data = {c["id"]: {"id": c["id"], "name": c["name"], "icon": c["icon"],
                          "total": 0, "covered": 0, "progress": 0.0}
                for c in CATEGORIES}

    for q in bank:
        dim_id = categorize(q.get("topic", ""))
        d = cat_data.get(dim_id)
        if d is None:
            d = cat_data.setdefault("other", {"id": "other", "name": "其他", "icon": "📌",
                                              "total": 0, "covered": 0, "progress": 0.0})
        d["total"] += 1
        if stats.get(q["id"], {}).get("times_asked", 0) > 0:
            d["covered"] += 1

    result = []
    for d in cat_data.values():
        if d["id"] == "other":
            continue  # 跳过「其他」类目
        if d["total"] > 0:
            d["progress"] = round(d["covered"] / d["total"] * 100, 1)
        result.append(d)

    return result


@app.get("/api/categories/{name}/questions", summary="获取某类目下所有题目")
async def category_questions(name: str):
    """返回指定类目下的所有题目"""
    from tools.question_bank import load_bank, _load_coverage
    from tools.knowledge_tree import CATEGORIES, categorize

    # 验证类目存在
    valid_names = {c["name"] for c in CATEGORIES}
    if name not in valid_names:
        raise HTTPException(status_code=404, detail=f"类目 '{name}' 不存在")

    bank = load_bank()
    coverage = _load_coverage()
    stats = coverage.get("question_stats", {})

    target_id = None
    for c in CATEGORIES:
        if c["name"] == name:
            target_id = c["id"]
            break

    questions = []
    for q in bank:
        if categorize(q.get("topic", "")) == target_id:
            qid = q["id"]
            questions.append({
                "id": qid,
                "question": q["question"],
                "answer": q.get("answer", ""),
                "asked": stats.get(qid, {}).get("times_asked", 0) > 0,
                "depth": q.get("depth", 1),
            })

    return questions


@app.get("/api/questions/search", summary="搜索题目")
async def search_questions(q: str = "", category: str = ""):
    """搜索题目，可按类目过滤

    Args:
        q: 搜索关键词
        category: 可选，类目名称
    """
    if not q.strip():
        return []

    from tools.question_bank import load_bank
    from tools.knowledge_tree import CATEGORIES, categorize

    bank = load_bank()
    keyword = q.lower().strip()

    # 如果指定了类目，先过滤类目
    target_id = None
    if category:
        for c in CATEGORIES:
            if c["name"] == category:
                target_id = c["id"]
                break

    results = []
    for bq in bank:
        if target_id and categorize(bq.get("topic", "")) != target_id:
            continue
        if keyword in bq.get("question", "").lower():
            results.append({
                "id": bq["id"],
                "question": bq["question"],
                "topic": bq.get("topic", ""),
                "answer": bq.get("answer", ""),
            })

    return results[:50]


# ── 题库（v0.6）──

@app.post("/api/questions/upload", summary="上传题库文件（PDF/DOCX/TXT）")
async def upload_questions(file: UploadFile = File(...)):
    """上传 PDF/DOCX/TXT 文件，调用 LLM 提取其中的面试题目，合并到题库"""
    if file.filename is None:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".pdf", ".docx", ".txt"):
        raise HTTPException(status_code=400, detail="仅支持 PDF、DOCX、TXT 文件")

    # 保存到临时文件
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        # Step 1: 解析文件为纯文本
        if suffix == ".txt":
            with open(tmp_path, "r", encoding="utf-8") as f:
                text = f.read()
        else:
            from tools.file_parser import parse_file
            text = await parse_file(tmp_path)

        if not text.strip():
            raise HTTPException(status_code=400, detail="文件解析后内容为空")

        # Step 2: LLM 提取结构化题目
        from tools.question_parser import parse_text_to_questions
        items = await parse_text_to_questions(text, _app_llm)

        if not items:
            raise HTTPException(status_code=400, detail="未能从文件中提取到面试题目")

        # Step 3: 合并入库
        from tools.question_bank import import_parsed, load_bank
        imported = import_parsed(items)
        bank = load_bank()

        return {
            "imported": imported,
            "total": len(bank),
            "message": f"成功导入 {imported} 道题目，题库现有 {len(bank)} 道",
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理失败: {e}")
    finally:
        import os
        os.unlink(tmp_path)


# ── 弱点画像（v0.7）──

@app.get("/api/profile", summary="获取弱点画像")
async def get_profile():
    """返回所有知识点的掌握度/弱点数据，按 weakness 降序排列"""
    from tools.profile import load_profile
    data = load_profile()
    topics = data.get("topics", {})

    # 构建 6 维能力评分
    from tools.knowledge_tree import build_dimensions
    dims = build_dimensions(topics)

    # 按 weakness 降序排列
    sorted_topics = sorted(
        topics.items(),
        key=lambda x: -x[1].get("weakness", 0),
    )

    result = []
    good_count = 0
    medium_count = 0
    weak_count = 0
    for topic_name, info in sorted_topics:
        w = info.get("weakness", 0)
        if w >= 3.5:
            level = "weak"
            label = "需要加强"
            weak_count += 1
        elif w >= 2.0:
            level = "medium"
            label = "需要巩固"
            medium_count += 1
        else:
            level = "good"
            label = "掌握良好"
            good_count += 1
        result.append({
            "topic": topic_name,
            "weakness": w,
            "avg_score": info.get("avg_score", 0),
            "count": info.get("count", 0),
            "last_seen": info.get("last_seen", ""),
            "level": level,
            "level_label": label,
        })

    # 最高弱点知识点加推荐
    recommend = ""
    if result and result[0]["weakness"] >= 2.0:
        recommend = f"建议优先训练：{result[0]['topic']}（弱点 {result[0]['weakness']}）"

    return {
        "total": len(result),
        "good_count": good_count,
        "medium_count": medium_count,
        "weak_count": weak_count,
        "recommend_focus": recommend,
        "topics": result,
        "dimensions": dims,
    }


# ── 导出（v0.7）──

DATA_DIR = Path(__file__).parent.parent / "data"


@app.get("/api/history/{record_id}/export", summary="导出面试记录")
async def export_history(record_id: str, format: str = "md"):
    """导出面试记录为 Markdown (.md) 或 Word (.docx)"""
    # 在子目录和根目录中查找
    record = None
    for sub_dir in ["jd", "full", ""]:
        dir_path = DATA_DIR / sub_dir if sub_dir else DATA_DIR
        filepath = dir_path / f"{record_id}.json"
        if filepath.exists():
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    record = json.load(f)
                break
            except Exception:
                continue
    if record is None:
        raise HTTPException(status_code=404, detail="记录不存在")

    from tools.exporter import export_markdown, export_docx

    if format == "docx":
        import tempfile
        from urllib.parse import quote
        tmp = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
        output = export_docx(record, tmp.name)
        from fastapi.responses import FileResponse
        return FileResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=quote(f"面试报告_{record_id}.docx"),
        )
    else:
        md = export_markdown(record)
        from fastapi.responses import Response
        from urllib.parse import quote
        filename = f"面试报告_{record_id}.md"
        return Response(
            content=md,
            media_type="text/markdown",
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
        )


@app.get("/api/categories/{name}/roadmap", summary="获取类目知识体系路线图")
async def category_roadmap(name: str):
    """返回该类目的层次化知识体系路线图（L1-L4）"""
    import os
    roadmap_dir = Path(__file__).parent.parent / "data" / "roadmaps"
    filepath = roadmap_dir / f"{name}.json"
    if filepath.exists():
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"category": name, "levels": []}


# ── 技术路线图（v0.21）──

ROADMAP_NAMES = {
    "01-text-representation": "文本表示演进",
    "02-sequence-modeling": "序列建模演进",
    "roadmap3_pretraining_paradigm": "预训练范式演进",
    "roadmap4_finetuning_paradigm": "微调范式演进",
    "roadmap5_alignment": "模型对齐演进",
    "06-retrieval-augmented": "检索增强演进",
    "07-inference-deployment": "推理部署演进",
    "08-qwen-evolution": "Qwen系列模型演进",
    "09-deepseek-evolution": "DeepSeek系列模型演进",
}

TAG_FILE = Path(__file__).parent.parent / "data" / "question_tags.json"


@app.get("/api/roadmap", summary="获取技术路线图列表")
async def list_roadmaps():
    """返回 7 条技术主线，每条含节点列表和关联题数"""
    if not TAG_FILE.exists():
        return []
    try:
        with open(TAG_FILE, "r", encoding="utf-8") as f:
            tags = json.load(f)
    except Exception:
        return []

    result = []
    for rname, nodes in tags.items():
        if not isinstance(nodes, dict):
            continue
        entry = {
            "id": rname,
            "name": ROADMAP_NAMES.get(rname, rname),
            "nodes": [],
            "total_questions": 0,
        }
        for nname, ninfo in nodes.items():
            if not isinstance(ninfo, dict):
                continue
            qids = ninfo.get("qids", [])
            if not isinstance(qids, list):
                qids = [qids] if qids else []
            entry["nodes"].append({
                "name": nname,
                "question_count": len(qids),
                "timeline": ninfo.get("timeline", ""),
                "evolves_from": ninfo.get("evolves_from", ""),
                "evolves_to": ninfo.get("evolves_to", ""),
            })
        entry["total_questions"] = sum(n["question_count"] for n in entry["nodes"])
        result.append(entry)
    return result


@app.get("/api/roadmap/{roadmap_id}/questions", summary="获取某条主线的关联题目")
async def get_roadmap_questions(roadmap_id: str):
    """返回某条主线所有节点的关联题目详情"""
    if not TAG_FILE.exists():
        return []
    try:
        with open(TAG_FILE, "r", encoding="utf-8") as f:
            tags = json.load(f)
    except Exception:
        return []

    nodes_data = tags.get(roadmap_id, {})
    if not isinstance(nodes_data, dict):
        return []

    from tools.question_bank import load_bank
    bank = load_bank()
    bank_by_id = {q["id"]: q for q in bank}
    result = []

    for nname, ninfo in nodes_data.items():
        if not isinstance(ninfo, dict):
            continue
        qids = ninfo.get("qids", [])
        if not isinstance(qids, list):
            qids = [qids] if qids else []
        questions = []
        for qid in qids:
            q = bank_by_id.get(qid)
            if q:
                questions.append({
                    "id": qid,
                    "question": q.get("question", ""),
                    "answer": (q.get("answer") or "")[:300],
                    "topic": q.get("topic", ""),
                })
        result.append({
            "name": nname,
            "timeline": ninfo.get("timeline", ""),
            "question_count": len(questions),
            "questions": questions,
        })
    return result


# ── 知识点卡片 API ──

ROADMAP_DIR = Path(__file__).parent.parent / "doc" / "roadmap"
CARD_DIR = ROADMAP_DIR / "cards"


@app.get("/api/roadmap/{roadmap_id}/content", summary="获取演进主线完整文档")
async def get_roadmap_content(roadmap_id: str):
    """返回某条技术主线的完整 Markdown 文档"""
    # ID → 文件名映射（question_tags 中的 ID 与文件名不一致）
    id_to_file = {
        "roadmap3_pretraining_paradigm": "03-pretraining-paradigm",
        "roadmap4_finetuning_paradigm": "04-finetuning-paradigm",
        "roadmap5_alignment": "05-alignment",
    }
    if roadmap_id in id_to_file:
        cf = ROADMAP_DIR / f"{id_to_file[roadmap_id]}.md"
        if cf.exists():
            try:
                with open(cf, "r", encoding="utf-8") as f:
                    return {"content": f.read(), "format": "markdown"}
            except Exception:
                pass

    # 尝试 roadmap_id.md
    cf = ROADMAP_DIR / f"{roadmap_id}.md"
    if cf.exists():
        try:
            with open(cf, "r", encoding="utf-8") as f:
                return {"content": f.read(), "format": "markdown"}
        except Exception:
            pass

    return {"content": "", "format": "text"}


# 节点名 → 卡片文件名映射
NODE_CARD_MAP = {
    "adapter": "adapter.md",
    "prefix_tuning": "prefix-tuning.md",
    "prompt_tuning": "prompt-tuning.md",
    "LoRA": "lora.md",
    "QLoRA": "qlora.md",
    "ORPO": "orpo.md",
    "full_finetune": "full-finetune.md",
    "SFT": "sft.md",
    "RLHF": "rlhf.md",
    "DPO": "dpo.md",
    "alignment_general": "alignment-general.md",
    "PEFT_general": "peft-general.md",
    "GPT_series": "gpt-series.md",
    "arch_comparison": "architecture-comparison.md",
    "Transformer": "transformer.md",
    "Dense Retrieval": "dense-retrieval.md",
    "Hybrid Retrieval": "hybrid-retrieval.md",
    "RAG": "rag.md",
    "Agentic RAG": "agentic-rag.md",
    "FlashAttention": "flash-attention.md",
    "vLLM PagedAttention": "vllm.md",
    "Quantization PTQ": "quantization-ptq.md",
    "Quantization QAT": "quantization-qat.md",
    "GQA/MQA": "gqa-mqa.md",
    "KV Cache Optimization": "kv-cache.md",
    "Continuous Batching": "continuous-batching.md",
    "Inference System Design": "inference-system.md",
    "BERT": "bert.md",
    "FP32 Inference": "fp32-inference.md",
}


@app.get("/api/roadmap/{roadmap_id}/card/{node_name}", summary="获取知识点卡片")
async def get_knowledge_card(roadmap_id: str, node_name: str):
    """返回指定技术节点的知识点卡片 Markdown 内容"""
    # FastAPI 路径解码后可能保留 %2F 字面量，手动恢复为 /
    from urllib.parse import unquote
    node_name = unquote(node_name)
    # 查找卡片文件
    card_file = None

    # 1. 直接映射
    if node_name in NODE_CARD_MAP:
        card_file = CARD_DIR / NODE_CARD_MAP[node_name]

    # 2. 按文件名模式匹配（去除空格/下划线，小写化匹配）
    if not card_file or not card_file.exists():
        import re
        base = re.sub(r'[\s_/]+', '-', node_name).lower()
        for f in CARD_DIR.glob("*.md"):
            if f.stem.lower() == base:
                card_file = f
                break

    # 3. 也搜索主线文档中对应节点
    if not card_file or not card_file.exists():
        name_map = {
            "roadmap3_pretraining_paradigm": "03-pretraining-paradigm",
            "roadmap4_finetuning_paradigm": "04-finetuning-paradigm",
            "roadmap5_alignment": "05-alignment",
        }
        doc_name = name_map.get(roadmap_id, roadmap_id)
        roadmap_file = Path(__file__).parent.parent / "doc" / "roadmap" / f"{doc_name}.md"
        if roadmap_file.exists():
            try:
                with open(roadmap_file, "r", encoding="utf-8") as f:
                    return {"content": extract_node_section(f.read(), node_name), "format": "text"}
            except Exception:
                pass

    if not card_file or not card_file.exists():
        return {"content": "", "format": "text"}

    try:
        with open(card_file, "r", encoding="utf-8") as f:
            content = f.read()
        return {"content": content, "format": "markdown"}
    except Exception:
        return {"content": "", "format": "text"}


def extract_node_section(md_content: str, node_name: str) -> str:
    """从主线文档中提取某个技术节点的内容（智能搜索 + 别名匹配）"""
    import re
    lines = md_content.split('\n')

    # 常见缩写别名映射
    ALIASES = {
        'Bag of Words': ['BoW', 'Bag-of-Words'],
        'TF-IDF / BM25': ['TF-IDF'],
        'Word2Vec / GloVe / FastText': ['Word2Vec'],
        'RNN / Vanilla RNN': ['RNN'],
        'LSTM / GRU': ['LSTM'],
        'Seq2Seq + Attention': ['Seq2Seq'],
        'GPT_series': ['GPT'],
        'arch_comparison': ['三大范式对比'],
        'full_finetune': ['Full Fine-tune'],
        'PEFT_general': ['PEFT'],
        'alignment_general': ['对齐'],
    }

    # 关键词列表（原始节点名 + 拆分 + 别名）
    keywords = [node_name]
    if '/' in node_name:
        keywords.extend(p.strip() for p in node_name.split('/'))
    if node_name in ALIASES:
        keywords.extend(ALIASES[node_name])

    # 跳过前 N 行（TOC / 页面导航）
    skip_toc = 15

    # 搜索策略：优先匹配标题行（## / ### 节点名），再匹配正文
    match_line = -1
    # 第一遍：找标题行匹配
    for kw in keywords:
        kw_lower = kw.lower()
        for i, line in enumerate(lines):
            if i < skip_toc:
                continue
            if re.match(r'^#{2,3}\s', line) and kw_lower in line.lower():
                match_line = i
                break
        if match_line >= 0:
            break
    # 第二遍：找正文匹配
    if match_line < 0:
        for kw in keywords:
            kw_lower = kw.lower()
            for i, line in enumerate(lines):
                if i < skip_toc:
                    continue
                if kw_lower in line.lower():
                    match_line = i
                    break
            if match_line >= 0:
                break
    # 第三遍：全文回退
    if match_line < 0:
        for kw in keywords:
            kw_lower = kw.lower()
            for i, line in enumerate(lines):
                if kw_lower in line.lower():
                    match_line = i
                    break
            if match_line >= 0:
                break

    if match_line < 0:
        return f"（未找到 {node_name} 的详细内容）"

    # 向上查找最近的 ## 或 ### 标题
    header_line = match_line
    while header_line > 0:
        if re.match(r'^(#{2,3})\s', lines[header_line]):
            break
        header_line -= 1

    # 向下收集内容直到下一个相同或更高级别标题
    header_match = re.match(r'^(#{2,3})\s', lines[header_line])
    header_level = len(header_match.group(1)) if header_match else 2

    result_lines = []
    for i in range(header_line, len(lines)):
        if i > header_line:
            m = re.match(r'^(#{2,3})\s', lines[i])
            if m and len(m.group(1)) <= header_level:
                break
        result_lines.append(lines[i])

    content = '\n'.join(result_lines).strip()
    if not content:
        return f"（未找到 {node_name} 的详细内容）"

    # 如果提取到的内容太短（< 80 chars，可能只是小标题），向后多取一些
    if len(content) < 80:
        more = []
        for i in range(header_line + len(result_lines), len(lines)):
            m = re.match(r'^(#{2,3})\s', lines[i])
            if m and len(m.group(1)) <= header_level:
                break
            more.append(lines[i])
        if more:
            content = content + '\n' + '\n'.join(more).strip()

    return content


# 挂载前端构建产物（必须在所有 API 路由之后）
frontend_dist = Path(__file__).parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
