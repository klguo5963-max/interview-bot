"""文件解析工具函数 — PDF/DOCX 文本提取

使用 PyMuPDF (fitz) 解析 PDF，python-docx 解析 DOCX。
纯本地解析，不调用 LLM。
"""
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# ── PDF 解析 ──


def parse_pdf(path: str | Path) -> str:
    """使用 PyMuPDF 提取 PDF 纯文本"""
    import fitz
    doc = fitz.open(path)
    pages = []
    for page in doc:
        text = page.get_text().strip()
        if text:
            pages.append(text)
    doc.close()
    return "\n\n".join(pages)


# ── DOCX 解析 ──


def parse_docx(path: str | Path) -> str:
    """使用 python-docx 提取 DOCX 纯文本"""
    from docx import Document
    doc = Document(str(path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


# ── 统一接口 ──


SUFFIX_MAP = {
    ".pdf": parse_pdf,
    ".docx": parse_docx,
}


async def parse_file(path: str | Path) -> str:
    """根据文件后缀自动选择解析器

    Args:
        path: 文件路径

    Returns:
        解析后的纯文本

    Raises:
        ValueError: 不支持的文件格式
        Exception: 解析过程中的异常
    """
    path = Path(path)
    suffix = path.suffix.lower()
    parser = SUFFIX_MAP.get(suffix)
    if parser is None:
        raise ValueError(f"不支持的文件格式: {suffix}，仅支持 PDF 和 DOCX")

    try:
        text = parser(path)
        logger.info(f"文件解析成功: {path.name} ({len(text)} chars)")
        return text
    except Exception as e:
        logger.error(f"文件解析失败: {path.name} - {e}")
        raise
