"""面试记录导出 — Markdown / DOCX"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def export_markdown(record: dict) -> str:
    """将面试记录导出为 Markdown 字符串"""
    config = record.get("config", {})
    report = record.get("report") or {}
    date = record.get("date", "")
    verdict = report.get("final_verdict", "")
    overall = report.get("overall_score", 0)

    lines = [
        f"# AI 面试报告",
        f"",
        f"**面试时间：** {date}",
        f"**岗位方向：** {(config.get('jd') or '')[:60]}",
        f"**面试结论：** {verdict}（{overall}分）",
        f"",
        f"---",
        f"",
    ]

    # 逐题
    for i, r in enumerate(record.get("rounds", []), 1):
        q_data = r.get("question") or {}
        question = q_data.get("question", "")
        answer = r.get("user_answer", "")
        eval_data = r.get("evaluation") or {}

        lines.append(f"## 第{i}题")
        lines.append(f"")
        lines.append(f"**题目：** {question}")
        if q_data.get("topic"):
            lines.append(f"**知识点：** {q_data['topic']}")
        lines.append(f"")
        lines.append(f"**你的回答：**")
        lines.append(f"> {answer}")
        lines.append(f"")

        # 追问
        for fi, (fup, fa) in enumerate(zip(r.get("follow_ups", []), r.get("drill_answers", [])), 1):
            lines.append(f"**追问{fi}：** {fup}")
            lines.append(f"> {fa}")
            lines.append(f"")

        # 评价
        score = eval_data.get("score", 0)
        if score:
            lines.append(f"**本题评分：** {score}/5")
            if eval_data.get("highlights"):
                lines.append(f"- ✅ 亮点：{eval_data['highlights']}")
            if eval_data.get("missing_points"):
                lines.append(f"- 🔍 可改进：{eval_data['missing_points']}")
            if eval_data.get("improvement"):
                lines.append(f"- 📈 建议：{eval_data['improvement']}")
        lines.append(f"")

    # 综合评价
    lines.append(f"---")
    lines.append(f"## 综合评价")
    lines.append(f"")
    lines.append(f"**总分：** {overall}/100")
    lines.append(f"**结论：** {verdict}")
    lines.append(f"")

    for d in report.get("dimensions", []):
        lines.append(f"**{d['name']}：** {d['score']}分")
        if d.get("summary"):
            lines.append(f"> {d['summary']}")
        lines.append(f"")

    if report.get("improvement_tips"):
        lines.append(f"**通关锦囊：**")
        for tip in report["improvement_tips"]:
            lines.append(f"- {tip}")
        lines.append(f"")

    if report.get("salary_fit"):
        lines.append(f"**薪资建议：** {report['salary_fit']}")

    return "\n".join(lines)


def export_docx(record: dict, output_path: str | Path) -> str:
    """将面试记录导出为 DOCX 文件

    Returns:
        输出文件的路径
    """
    from docx import Document
    from docx.shared import Pt, Inches, RGBColor

    doc = Document()

    # 标题
    title = doc.add_heading("AI 面试报告", level=0)

    config = record.get("config", {})
    report = record.get("report") or {}

    doc.add_paragraph(f"面试时间：{record.get('date', '')}")
    doc.add_paragraph(f"岗位方向：{(config.get('jd') or '')[:60]}")
    verdict = report.get("final_verdict", "")
    overall = report.get("overall_score", 0)
    doc.add_paragraph(f"面试结论：{verdict}（{overall}分）")
    doc.add_paragraph("")

    # 逐题
    for i, r in enumerate(record.get("rounds", []), 1):
        q_data = r.get("question") or {}
        question = q_data.get("question", "")
        answer = r.get("user_answer", "")
        eval_data = r.get("evaluation") or {}

        doc.add_heading(f"第{i}题", level=1)
        p = doc.add_paragraph()
        run = p.add_run(f"题目：{question}")
        run.bold = True

        if q_data.get("topic"):
            doc.add_paragraph(f"知识点：{q_data['topic']}")

        doc.add_paragraph("你的回答：")
        doc.add_paragraph(answer)

        for fi, (fup, fa) in enumerate(zip(r.get("follow_ups", []), r.get("drill_answers", [])), 1):
            doc.add_paragraph(f"追问{fi}：{fup}")
            doc.add_paragraph(fa)

        score = eval_data.get("score", 0)
        if score:
            doc.add_paragraph(f"评分：{score}/5")
            if eval_data.get("highlights"):
                doc.add_paragraph(f"亮点：{eval_data['highlights']}")
            if eval_data.get("missing_points"):
                doc.add_paragraph(f"可改进：{eval_data['missing_points']}")
            if eval_data.get("improvement"):
                doc.add_paragraph(f"建议：{eval_data['improvement']}")
        doc.add_paragraph("")

    # 综合评价
    doc.add_heading("综合评价", level=1)
    doc.add_paragraph(f"总分：{overall}/100")
    doc.add_paragraph(f"结论：{verdict}")

    for d in report.get("dimensions", []):
        doc.add_paragraph(f"{d['name']}：{d['score']}分")
        if d.get("summary"):
            doc.add_paragraph(d["summary"])

    if report.get("improvement_tips"):
        doc.add_paragraph("通关锦囊：")
        for tip in report["improvement_tips"]:
            doc.add_paragraph(tip, style="List Bullet")

    if report.get("salary_fit"):
        doc.add_paragraph(f"薪资建议：{report['salary_fit']}")

    doc.save(str(output_path))
    return str(output_path)
