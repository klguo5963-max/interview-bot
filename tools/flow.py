"""面试流程编排 — SSE 全流式

interview_flow() 是一个 async generator，产出 SSE 事件。
遇到需要用户回答时，await session.wait_for_answer() 暂停，
由 POST /api/interview/answer 通过 session.submit_answer() 唤醒。
"""
import json
import logging
from pathlib import Path
from typing import AsyncGenerator

from schema.session import InterviewSession, RoundRecord
from tools.llm_client import LLMClient
from tools.questions import analyze_project_deep, generate_project_questions, load_matching_project_docs
from tools.evaluator import evaluate_single, evaluate_all

logger = logging.getLogger(__name__)

# ── Prompt ──

ITERATIVE_FOLLOWUP_PROMPT = """你是一位资深技术面试官，正在对候选人进行深度递进追问。

岗位要求：{jd_context}

候选人项目经验：
{project_context}

面试题：{question}

对话历史（主回答 + 所有追问问答）：
{conversation_history}

当前追问深度：第 {depth} 轮（共最多 5 轮）

递进轨迹（当前需聚焦第 {depth} 层）：
1. 实现细节 — 「xxx 这部分具体怎么实现的？用了什么库/框架/设计模式？」
2. 设计决策 — 「为什么选这个方案？当时对比过哪些替代方案？决策依据是什么？」
3. 权衡取舍 — 「这个方案舍弃了什么？代价是什么？什么时候会反悔这个选择？」
4. 边界痛点 — 「踩过什么坑？极限情况怎么处理？线上出过什么问题？怎么做容灾？」
5. 举一反三 — 「如果场景变了（规模x10/技术栈不同），你会怎么重新设计？现有方案的瓶颈在哪？」

追问要求：
1. 锚定具体项目：追问必须提到候选人项目名称或具体技术栈
2. 不跳跃：聚焦第 {depth} 层「{depth_focus}」，不要跳到更深层级
3. 基于回答追问：候选人上一轮说了什么，就问什么相关的
4. 换技术维度：如果上一轮追问了某个技术点（如缓存），本轮换另一个（如数据库/API设计/部署）
5. 充分终止：如果项目核心经验都已覆盖，返回空 follow_up 表示本轮无需追问

已覆盖的方向（避免重复）：{asked_directions}

输出 JSON: {{"follow_up": "追问内容（或空字符串表示无需追问）"}}"""

DEPTH_FOCUS = {
    1: "实现细节 — 追问技术实现的具体方式、代码层面的做法",
    2: "设计决策 — 追问为什么选择这个方案、当时的决策依据",
    3: "权衡取舍 — 追问方案代价、舍弃了什么、什么场景下会后悔",
    4: "边界痛点 — 追问踩过的坑、极限情况、线上问题、容灾设计",
    5: "举一反三 — 追问场景变化后的重新设计、现有方案的瓶颈",
}


# ── SSE 事件类型 ──

def ev_status(msg: str) -> dict:
    return {"type": "status", "message": msg}

def ev_question(text: str, index: int = 0, total: int = 0) -> dict:
    return {"type": "question", "text": text, "index": index, "total": total}

def ev_intro(text: str = "请先简单介绍一下你自己，特别是你做过哪些 AI 相关的项目？") -> dict:
    return {"type": "intro", "text": text}

def ev_follow_up(text: str) -> dict:
    return {"type": "follow_up", "text": text}

def ev_awaiting() -> dict:
    return {"type": "awaiting_answer"}

def ev_evaluation(data: dict) -> dict:
    return {"type": "evaluation", "data": data}

def ev_report(data: dict) -> dict:
    return {"type": "report", "data": data}

def ev_error(msg: str) -> dict:
    return {"type": "error", "message": msg}

def ev_done() -> dict:
    return {"type": "done"}


# ── 流程编排 ──


async def interview_flow(
    session: InterviewSession,
    llm: LLMClient,
    mode: str = "jd",
) -> AsyncGenerator[dict, None]:
    """面试全流程 async generator

    Args:
        mode: "jd" = 按岗位出题, "full" = 全维练习
    """
    resume = session.resume
    jd = session.jd
    session.mode = mode
    projects = []
    deep_projects = []
    intro_answer = ""

    try:
        # ── Step 0: 自我介绍环节（仅 jd 模式）──
        if mode == "jd":
            yield ev_intro()
            yield ev_awaiting()
            intro_answer = await session.wait_for_answer()
            if intro_answer.strip():
                from tools.questions import extract_project_tech
                intro_projects = await extract_project_tech(intro_answer, llm)
                if intro_projects:
                    projects.extend(intro_projects)
                    logger.info(f"自我介绍提取项目: {[p['name'] for p in intro_projects]}")

        # ── Step 1: 分析项目 ──
        if mode == "full":
            category = getattr(session, 'category', '')
            yield ev_status(f"正在从类目「{category}」选取题目...")
            topics = []
        else:
            yield ev_status("正在分析简历和项目经验...")
            # 深度分析简历项目（用于全项目出题 + 追问）
            deep_projects = await analyze_project_deep(resume, llm)
            if deep_projects:
                logger.info(f"深度分析到 {len(deep_projects)} 个项目: {[p['name'] for p in deep_projects]}")
            else:
                logger.info("未从简历中分析到项目经验")

        # ── Step 2: 生成题目 ──
        status_msg = "正在生成面试题..." if mode == "full" else "正在准备面试题..."
        yield ev_status(status_msg)
        from tools.question_bank import get_topics_covered, add_questions_from_history, add_question, get_asked_questions
        from tools.question_bank import grade_all_questions, grade_depth_all, update_coverage as update_q_coverage
        add_questions_from_history()
        grade_all_questions()
        grade_depth_all()

        covered = ""
        asked_qids = []
        questions = []
        asked_before = 0
        from schema.question import QuestionItem

        if mode == "jd":
            project_qs = []
            # 全项目题：3-5 道（实现细节 + 技术选型 + 痛点挑战）
            if deep_projects:
                from tools.question_bank import load_asked_project_directions
                asked_directions = load_asked_project_directions(resume)
                # v0.26: 加载匹配的项目面试文档
                matched_docs = load_matching_project_docs(resume, jd)
                project_qs = await generate_project_questions(
                    deep_projects, jd, llm,
                    covered_directions=asked_directions,
                    project_docs=matched_docs if matched_docs else None,
                )
                for q in project_qs:
                    qi = QuestionItem(
                        question=q.question,
                        answer="",
                        topic=q.topic,
                        priority=q.priority,
                        depth=q.depth,
                    )
                    questions.append(qi)
            # JD 模式 LLM 题按 topic 标记题库中同 topic 题为已出
            # 确保全维模式不会再把题库中同主题的题当作"未出过"
            if project_qs:
                from tools.question_bank import load_bank
                jd_topics = {q.topic for q in project_qs if q.topic}
                bank = load_bank()
                for bq in bank:
                    if bq.get("topic") in jd_topics and bq.get("id"):
                        if bq["id"] not in asked_qids:
                            asked_qids.append(bq["id"])
            # JD 模式：纯项目题，不补题库题（每个人的项目不同，不应有通用题）
            logger.info(f"JD模式: {len(questions)} 道全项目题")
            # 防护：如果题目为空，说明项目分析或出题失败，不应继续
            if not questions:
                logger.error(f"JD模式出题失败: deep_projects={len(deep_projects) if deep_projects else 0}, "
                            f"intro_projects={len(projects) if projects else 0}")
                if not deep_projects:
                    yield ev_error("未能从简历中提取到项目经验。请确认简历包含具体的项目描述（项目名称、技术栈、架构、职责）。")
                else:
                    yield ev_error("未能生成面试题。请重试或调整简历/岗位描述的详细程度。")
                yield ev_done()
                return
        else:
            # 全维模式：按类目取所有题（不限数量）
            category = getattr(session, 'category', '')
            if not category:
                yield ev_error("全维练习请选择类目")
                yield ev_done()
                return
            from tools.question_bank import get_category_questions, get_category_total
            bank_qs = get_category_questions(category)
            if not bank_qs:
                yield ev_status(f"类目「{category}」暂无题目")
            # 检测是否全覆盖 → 直接提示结束，不走轮转
            from tools.question_bank import is_category_full
            if is_category_full(category):
                yield ev_status(f"🎉 类目「{category}」所有题目已出完！你可以选择其他类目继续练习。")
                yield ev_done()
                return
            # 按标准化文本去重（题库有格式微小不同但内容相同的题）
            import re
            def _norm(t):
                t = re.sub(r'\s+', ' ', t.strip())
                for a, b in [('（','('), ('）',')'), ('\u201c',"'"), ('\u201d',"'"), ('\u2018',"'"), ('\u2019',"'")]:
                    t = t.replace(a, b)
                return t
            seen_norms = set()
            for bq in bank_qs:
                norm = _norm(bq['question'])
                if norm in seen_norms:
                    continue
                seen_norms.add(norm)
                qi = QuestionItem(
                    question=bq['question'],
                    answer=bq.get("answer", ""),
                    topic=bq.get("topic", ""),
                )
                questions.append(qi)
                if bq.get("id"):
                    asked_qids.append(bq["id"])
            # 进度显示
            category_total = get_category_total(category)
            asked_before = category_total - len(questions)
            progress_total = category_total
            logger.info(f"全维模式: {len(questions)} 道题（类目: {category}, 已出: {asked_before}）")
        session.question_pool = questions
        # 新题目入库（仅非全维模式的题目，全维模式题目已来自题库）
        if mode != "full":
            for q in questions:
                new_id = add_question(q.question, q.answer, q.topic, source="history")
                if new_id and new_id not in asked_qids:
                    asked_qids.append(new_id)
        logger.info(f"生成 {len(questions)} 道题（已覆盖知识点: {covered or '无'}）")

        # 进度显示：全维模式用已出 + 当前题号/类目总题数，JD 模式用当前会话题数
        if mode == "full":
            progress_total = get_category_total(category)
        else:
            progress_total = len(questions)

        # ── Step 3: 逐轮面试 ──
        for qi, q_item in enumerate(questions):
            round_rec = RoundRecord(question=q_item)
            session.rounds.append(round_rec)
            session.current_index = qi

            # 发题
            display_index = (asked_before if mode == "full" else 0) + qi + 1
            yield ev_question(q_item.question, index=display_index, total=progress_total)

            # 先让输入框出来，不阻塞
            yield ev_awaiting()

            # v0.23: 参考答案 —— 仅 full 模式，JD 模式无预设答案
            if mode != "jd":
                ref_answer = getattr(q_item, 'answer', '') or ''
                if ref_answer:
                    round_rec.reference_answer = ref_answer
                    yield {"type": "reference_answer", "text": ref_answer, "question_index": display_index}
                    logger.info(f"📦 使用缓存答案 (Q{qi + 1})")
                else:
                    ref_answer = await generate_reference_answer(q_item.question, llm)
                    if ref_answer:
                        round_rec.reference_answer = ref_answer
                        yield {"type": "reference_answer", "text": ref_answer, "question_index": display_index}

            answer = await session.wait_for_answer()
            round_rec.answer = answer

            # 追问：JD 模式深度递进（每轮 1 道，基于之前所有回答迭代生成）
            if mode == "jd":
                MAX_FOLLOWUP_DEPTH = 5
                all_answers = [answer]
                for fup_round in range(1, MAX_FOLLOWUP_DEPTH + 1):
                    next_fup = await generate_iterative_followup(
                        question=q_item.question,
                        all_answers=all_answers,
                        resume=resume,
                        projects=deep_projects or projects,
                        llm=llm,
                        jd=jd,
                        previous_followups=list(round_rec.follow_ups),
                        current_depth=fup_round,
                    )
                    if not next_fup:
                        break
                    round_rec.follow_ups.append(next_fup)
                    yield ev_follow_up(next_fup)
                    yield ev_awaiting()
                    fup_answer = await session.wait_for_answer()
                    round_rec.drill_answers.append(fup_answer)
                    all_answers.append(fup_answer)
                    ignorance_keywords = ("不知道", "不会", "不了解", "没学过",
                                          "不懂", "不清楚", "没接触过", "没做过")
                    if any(kw in fup_answer for kw in ignorance_keywords):
                        break

            # 单题评价（合并所有追问内容）
            yield ev_status("正在评价本题回答...")
            full_answer = answer
            for fi, (fup, fup_ans) in enumerate(zip(round_rec.follow_ups, round_rec.drill_answers)):
                full_answer += f"\n[追问{fi+1}] {fup}\n[回答] {fup_ans}"
            eval_result = await evaluate_single(q_item.question, full_answer, llm)
            round_rec.evaluation = eval_result
            yield ev_evaluation(eval_result.model_dump())
            # 每轮即时更新覆盖度（防止 SSE 断连丢失，仅传当前题 ID）
            if qi < len(asked_qids) and asked_qids[qi]:
                update_q_coverage([asked_qids[qi]])
            # 关键词匹配标记文本相似题目（每轮都做）
            from tools.question_bank import mark_related_asked as _mra
            _mra(session.rounds, asked_qids)
            # 持久化 asked_qids 供 resume 流程使用
            session._asked_qids = asked_qids
            # 每轮完成后持久化，支持断点续面
            _save_running_session(session)
            # 停止信号检查
            if getattr(session, 'stop_requested', False):
                logger.info(f"用户请求停止面试")
                break

        # ── Step 4: 综合评价（仅 JD 模式）──
        if mode != "full":
            yield ev_status("所有题目完成，正在生成综合评价报告...")
            qa_pairs = []
            for r in session.rounds:
                # 将多轮追问合并为字符串传给综合评价
                fup_str = "\n".join(
                    f"追问{fi+1}：{f}" for fi, f in enumerate(r.follow_ups)
                ) if r.follow_ups else ""
                drill_str = "\n".join(
                    f"回答{fi+1}：{a}" for fi, a in enumerate(r.drill_answers)
                ) if r.drill_answers else ""
                qa_pairs.append((
                    r.question.question, r.answer,
                    fup_str, drill_str,
                ))
            job_context = f"岗位描述：{jd}\n简历：{resume}"
            report = await evaluate_all(qa_pairs, job_context, llm)
            session.final_report = report
            yield ev_report(report.model_dump())
        # 存档（停止时也存档，让用户能看到历史记录）
        from tools.archiver import archive_interview
        await archive_interview(session)
        # 更新弱点画像
        from tools.profile import update_profile
        update_profile(session.rounds)
        # 回填答案
        if asked_qids:
            from tools.question_bank import backfill_answers
            await backfill_answers(session.rounds, asked_qids, llm)
        # 记录已问过的项目题方向（JD 模式去重）
        if mode == "jd" and hasattr(session, 'question_pool') and session.question_pool:
            from tools.question_bank import save_asked_project_directions
            directions = []
            for q in session.question_pool:
                topic = getattr(q, 'topic', '') or ''
                q_text = getattr(q, 'question', '') or ''
                hint = q_text[:30].rstrip("？?，, ")
                directions.append(f"{topic}：{hint}" if topic else hint)
            save_asked_project_directions(resume, directions)
        # 面试完成，清理 running 文件
        _cleanup_running_session(session)
        yield ev_done()

    except Exception as e:
        logger.exception("面试流程异常")
        # 异常时也存档（保留已有的回答）
        try:
            from tools.archiver import archive_interview
            await archive_interview(session)
        except Exception:
            pass
        _cleanup_running_session(session)
        yield ev_error(f"面试流程异常: {e}")
        yield ev_done()


# ── 全维练习：知识点选择 ──

_DEFAULT_TOPICS = {
    "大模型原理": ["Transformer", "注意力机制", "位置编码"],
    "RAG与知识检索": ["RAG", "Embedding"],
    "Agent智能体": ["Agent", "Function Calling"],
    "微调与对齐": ["微调", "RLHF"],
    "提示与交互": ["提示工程"],
    "工程与架构": ["系统设计", "模型部署"],
}


def _select_full_dimension_topics() -> list[str]:
    """全维练习模式：从6个维度选出题次数最少的 topic"""
    from tools.profile import load_profile
    from tools.knowledge_tree import categorize, DIMENSIONS
    from tools.question_bank import load_bank

    profile = load_profile()
    known_topics = profile.get("topics", {})
    bank = load_bank()
    selected = []

    for dim in DIMENSIONS:
        dim_topics = set()
        for q in bank:
            t = q.get("topic", "").strip()
            if t and categorize(t) == dim["id"]:
                dim_topics.add(t)

        if not dim_topics:
            selected.extend(_DEFAULT_TOPICS.get(dim["name"], []))
            continue

        topic_counts = [(t, known_topics.get(t, {}).get("count", 0)) for t in dim_topics]
        topic_counts.sort(key=lambda x: x[1])
        selected.extend(t for t, _ in topic_counts[:2])

    return selected[:10]


# ── 参考答案生成（v0.23）──


async def generate_reference_answer(question: str, llm: LLMClient) -> str:
    """根据面试题生成参考答案

    使用精简的面试回答框架 prompt，不再加载 15KB SKILL.md 文件。
    """
    if not question.strip():
        return ""

    from pydantic import BaseModel

    class RefAnswer(BaseModel):
        answer: str

    system_prompt = """你是资深AI技术面试官，为技术面试题写口语化参考答案。

要求：
1. 口语化：用"我们""说白了"这类词，不用"首先其次"
2. 有取舍：不仅说做了什么，说为什么选这个不选那个
3. 有数据：每个数字附带测量方式（线上跑多久、什么环境测的）
4. 有边界：主动说局限，留追问钩子
5. 控制长度：简单问题3-4句话，复杂问题不超过300字

输出 JSON: {"answer": "..."}"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"题目：{question}"},
    ]

    try:
        result = await llm.call(messages=messages, response_format=RefAnswer)
        return result.answer.strip()
    except Exception as e:
        logger.warning(f"生成参考答案失败: {e}")
        return ""


async def generate_iterative_followup(
    question: str,
    all_answers: list[str],
    resume: str,
    projects: list[dict],
    llm: LLMClient,
    jd: str = "",
    previous_followups: list[str] | None = None,
    current_depth: int = 1,
) -> str:
    """迭代生成 1 道深度递进追问

    每轮基于所有历史回答（主回答 + 之前追问回答）生成下一道追问，
    按 5 层递进轨迹逐步深入：实现细节 → 设计决策 → 权衡取舍 → 边界痛点 → 举一反三。
    """
    previous_followups = previous_followups or []

    # 构建对话历史
    history_parts = [f"主回答：{all_answers[0]}"]
    for fi, fup in enumerate(previous_followups):
        ans_idx = fi + 1
        ans = all_answers[ans_idx] if ans_idx < len(all_answers) else ""
        history_parts.append(f"追问{fi+1}：{fup}\n回答{fi+1}：{ans}")
    conversation_history = "\n".join(history_parts)

    # 构建项目上下文
    project_lines = []
    for p in projects:
        line = f"- 项目【{p.get('name', '未知')}】"
        if p.get("tech"):
            line += f"\n  技术栈：{'、'.join(p['tech'])}"
        if p.get("architecture"):
            line += f"\n  架构：{p['architecture']}"
        if p.get("decision"):
            line += f"\n  关键决策：{p['decision']}"
        if p.get("constraints"):
            line += f"\n  约束：{p['constraints']}"
        if p.get("challenges"):
            line += f"\n  挑战：{p['challenges']}"
        project_lines.append(line)
    project_context = "\n".join(project_lines) if project_lines else "无明确项目经验"

    depth_focus = DEPTH_FOCUS.get(current_depth, "技术深度追问")
    jd_context = jd if jd else "未提供岗位描述"
    asked_str = "、".join(previous_followups[-3:]) if previous_followups else "无"

    from pydantic import BaseModel

    class _FollowUp(BaseModel):
        follow_up: str = ""

    messages = [
        {"role": "system", "content": ITERATIVE_FOLLOWUP_PROMPT.format(
            jd_context=jd_context,
            project_context=project_context,
            question=question,
            conversation_history=conversation_history,
            depth=current_depth,
            depth_focus=depth_focus,
            asked_directions=asked_str,
        )},
    ]

    try:
        result = await llm.call(messages=messages, response_format=_FollowUp)
        parsed: _FollowUp = result
        fup = parsed.follow_up.strip()
        return fup if fup else ""
    except Exception as e:
        logger.warning(f"生成第 {current_depth} 轮追问失败: {e}")

    return ""


# ── 断点续面：running session 持久化（v0.16）──

RUNNING_DIR = Path(__file__).parent.parent / "data" / "running"


def _save_running_session(session) -> None:
    """将 session 状态持久化到 data/running/{session_id}.json"""
    if not session.session_id:
        return
    RUNNING_DIR.mkdir(parents=True, exist_ok=True)
    filepath = RUNNING_DIR / f"{session.session_id}.json"
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(session.to_dict(), f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"持久化 session {session.session_id} 失败: {e}")


def _cleanup_running_session(session) -> None:
    """面试完成后删除 running 文件"""
    if not session.session_id:
        return
    filepath = RUNNING_DIR / f"{session.session_id}.json"
    try:
        if filepath.exists():
            filepath.unlink()
    except Exception as e:
        logger.warning(f"清理 running session {session.session_id} 失败: {e}")


def load_running_session(session_id: str):
    """从 data/running/ 加载持久化的 session"""
    from schema.session import InterviewSession
    filepath = RUNNING_DIR / f"{session_id}.json"
    if not filepath.exists():
        return None
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        return InterviewSession.from_dict(data)
    except Exception as e:
        logger.warning(f"加载 running session {session_id} 失败: {e}")
        return None


async def resume_interview_flow(
    session: InterviewSession,
    llm: LLMClient,
) -> AsyncGenerator[dict, None]:
    """恢复半途中断的面试"""
    mode = session.mode or "jd"
    resume = session.resume
    jd = session.jd
    done_count = len(session.rounds)
    category = getattr(session, 'category', '')

    if mode == "full":
        # 全维模式：不从保存的 question_pool 恢复，重新从题库取未出题
        from tools.question_bank import get_category_questions, get_category_total
        from schema.question import QuestionItem
        bank_qs = get_category_questions(category)
        questions = []
        asked_qids = []
        for bq in bank_qs:
            qi = QuestionItem(question=bq['question'], answer=bq.get("answer", ""), topic=bq.get("topic", ""))
            questions.append(qi)
            if bq.get("id"):
                asked_qids.append(bq["id"])
        progress_total = get_category_total(category)
        done_count = 0  # 从头开始（已出过的题已被 get_category_questions 排除）
        logger.info(f"恢复全维面试: 已有 {len(session.rounds)} 轮记录，继续出 {len(questions)} 道未出题")
    else:
        # JD 模式：使用保存的 question_pool
        questions = session.question_pool or []
        asked_qids = getattr(session, '_asked_qids', [])
        progress_total = len(questions)
        logger.info(f"恢复面试 {session.session_id}: 已完成 {done_count}/{len(questions)} 题")

    from tools.question_bank import update_coverage as update_q_coverage
    from tools.question_bank import mark_related_asked

    try:
        yield ev_status(f"恢复面试 — 继续第 {done_count + 1}/{progress_total} 题")

        for qi, q_item in enumerate(questions):
            if qi < done_count:
                continue  # 跳过已完成的

            round_rec = RoundRecord(question=q_item)
            session.rounds.append(round_rec)
            session.current_index = qi

            yield ev_question(q_item.question, index=qi + 1, total=progress_total)
            yield ev_awaiting()

            # v0.23: 参考答案 —— 仅 full 模式
            if mode != "jd":
                ref_answer = getattr(q_item, 'answer', '') or ''
                if ref_answer:
                    round_rec.reference_answer = ref_answer
                    yield {"type": "reference_answer", "text": ref_answer, "question_index": qi + 1}
                else:
                    ref_answer = await generate_reference_answer(q_item.question, llm)
                    if ref_answer:
                        round_rec.reference_answer = ref_answer
                        yield {"type": "reference_answer", "text": ref_answer, "question_index": qi + 1}

            answer = await session.wait_for_answer()
            round_rec.answer = answer

            if mode == "jd":
                deep_projects = getattr(session, '_deep_projects', [])
                from tools.questions import extract_project_tech
                projects = await extract_project_tech(resume, llm)
                if not deep_projects:
                    from tools.questions import analyze_project_deep
                    deep_projects = await analyze_project_deep(resume, llm)
                # 深度递进追问（迭代，每轮 1 道）
                MAX_FOLLOWUP_DEPTH = 5
                all_answers = [answer]
                for fup_round in range(1, MAX_FOLLOWUP_DEPTH + 1):
                    next_fup = await generate_iterative_followup(
                        question=q_item.question,
                        all_answers=all_answers,
                        resume=resume,
                        projects=deep_projects or projects,
                        llm=llm,
                        jd=session.jd,
                        previous_followups=list(round_rec.follow_ups),
                        current_depth=fup_round,
                    )
                    if not next_fup:
                        break
                    round_rec.follow_ups.append(next_fup)
                    yield ev_follow_up(next_fup)
                    yield ev_awaiting()
                    fup_answer = await session.wait_for_answer()
                    round_rec.drill_answers.append(fup_answer)
                    all_answers.append(fup_answer)
                    ignorance_keywords = ("不知道", "不会", "不了解", "没学过",
                                          "不懂", "不清楚", "没接触过", "没做过")
                    if any(kw in fup_answer for kw in ignorance_keywords):
                        break

            yield ev_status("正在评价本题回答...")
            full_answer = answer
            for fi, (fup, fup_ans) in enumerate(zip(round_rec.follow_ups, round_rec.drill_answers)):
                full_answer += f"\n[追问{fi+1}] {fup}\n[回答] {fup_ans}"
            from tools.evaluator import evaluate_single
            eval_result = await evaluate_single(q_item.question, full_answer, llm)
            round_rec.evaluation = eval_result
            yield ev_evaluation(eval_result.model_dump())
            # 每轮即时更新覆盖度（仅传当前题 ID）
            if qi < len(asked_qids) and asked_qids[qi]:
                update_q_coverage([asked_qids[qi]])
            mark_related_asked(session.rounds, asked_qids)
            session._asked_qids = asked_qids
            _save_running_session(session)
            if getattr(session, 'stop_requested', False):
                logger.info(f"恢复面试中用户请求停止")
                break

        # Step 4 同上
        if mode != "full":
            yield ev_status("所有题目完成，正在生成综合评价报告...")
            qa_pairs = []
            for r in session.rounds:
                fup_str = "\n".join(
                    f"追问{fi+1}：{f}" for fi, f in enumerate(r.follow_ups)
                ) if r.follow_ups else ""
                drill_str = "\n".join(
                    f"回答{fi+1}：{a}" for fi, a in enumerate(r.drill_answers)
                ) if r.drill_answers else ""
                qa_pairs.append((r.question.question, r.answer, fup_str, drill_str))
            job_context = f"岗位描述：{jd}\n简历：{resume}"
            from tools.evaluator import evaluate_all
            report = await evaluate_all(qa_pairs, job_context, llm)
            session.final_report = report
            yield ev_report(report.model_dump())
        # 存档（停止时也存档）
        from tools.archiver import archive_interview
        await archive_interview(session)
        # 更新弱点画像
        from tools.profile import update_profile
        update_profile(session.rounds)
        if asked_qids:
            from tools.question_bank import backfill_answers
            await backfill_answers(session.rounds, asked_qids, llm)
        if mode == "jd":
            from tools.question_bank import save_asked_project_directions
            directions = []
            for q in questions:
                topic = getattr(q, 'topic', '') or ''
                q_text = getattr(q, 'question', '') or ''
                hint = q_text[:30].rstrip("？?，, ")
                directions.append(f"{topic}：{hint}" if topic else hint)
            save_asked_project_directions(resume, directions)
        _cleanup_running_session(session)
        yield ev_done()

    except Exception as e:
        logger.exception("恢复面试流程异常")
        try:
            from tools.archiver import archive_interview
            await archive_interview(session)
        except Exception:
            pass
        _cleanup_running_session(session)
        yield ev_error(f"恢复面试异常: {e}")
        yield ev_done()
