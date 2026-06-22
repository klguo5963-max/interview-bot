#!python3.11
"""批量导入面试题库 — 扫描本地文件夹，解析文件并提取题目入库

用法:
    PYTHONPATH=$PWD .venv/bin/python3.11 scripts/batch_import.py <目录路径>

    # Windows 路径也会自动转换
    PYTHONPATH=$PWD .venv/bin/python3.11 scripts/batch_import.py D:\\面试资料
    PYTHONPATH=$PWD .venv/bin/python3.11 scripts/batch_import.py /mnt/d/面试资料

流程:
    1. 递归扫描目录下的 .pdf .docx .txt 文件
    2. 解析纯文本（PDF/DOCX 用 file_parser, TXT 直接读）
    3. 调 LLM 提取结构化面试题目
    4. 合并入库（自动去重）
    5. 跳过未发现题目的文件（笔记、论文等）
"""
import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path

# 项目根目录
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from tools.llm_client import LLMClient
from tools.question_parser import parse_text_to_questions
from tools.question_bank import import_parsed, load_bank
from schema.config import SystemConfig


# ── 路径处理 ──


SUPPORTED_SUFFIXES = {".pdf", ".docx", ".txt"}


def normalize_path(raw: str) -> Path:
    """将 Windows 路径或 WSL 路径转为真实路径

    支持:
      D:\\面试资料       → /mnt/d/面试资料
      D:/面试资料        → /mnt/d/面试资料
      /mnt/d/面试资料    → 原样
      ./面试资料          → 相对 ROOT
    """
    # Windows 路径转换: D:\xxx or D:/xxx → /mnt/d/xxx
    m = re.match(r"^([A-Za-z]):[\\/](.*)", raw)
    if m:
        drive = m.group(1).lower()
        rest = m.group(2).replace("\\", "/")
        return Path(f"/mnt/{drive}/{rest}")

    path = Path(raw)
    if not path.is_absolute():
        path = ROOT / path
    return path


def scan_files(directory: Path) -> list[Path]:
    """递归扫描目录下的所有支持文件"""
    if not directory.exists():
        print(f"  ❌ 目录不存在: {directory}")
        sys.exit(1)

    files = []
    for entry in directory.rglob("*"):
        if entry.is_file() and entry.suffix.lower() in SUPPORTED_SUFFIXES:
            files.append(entry)

    # 按修改时间排序，方便追踪
    files.sort(key=lambda f: f.stat().st_mtime)
    return files


# ── 文件解析 ──


def read_txt(path: Path) -> str:
    """读取 TXT 文件，自动检测编码"""
    encodings = ["utf-8", "gbk", "gb2312", "gb18030", "utf-16"]
    for enc in encodings:
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    return path.read_text(encoding="utf-8", errors="replace")


async def parse_file_text(path: Path) -> str:
    """解析文件为纯文本"""
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return read_txt(path)
    else:
        from tools.file_parser import parse_file
        return await parse_file(path)


# ── 主流程 ──


def print_sep(char="─", width=60):
    print(char * width)


async def main():
    if len(sys.argv) < 2:
        print("用法: PYTHONPATH=$PWD .venv/bin/python3.11 scripts/batch_import.py <目录路径>")
        sys.exit(1)

    dir_path = normalize_path(sys.argv[1])
    print(f"\n📂 扫描目录: {dir_path}")
    files = scan_files(dir_path)

    if not files:
        print("  ⚠️  未找到 .pdf、.docx 或 .txt 文件")
        sys.exit(0)

    print(f"  找到 {len(files)} 个可解析文件\n")

    # 加载配置
    config_path = ROOT / "config" / "config.json"
    if not config_path.exists():
        print(f"  ❌ 配置文件不存在: {config_path}")
        sys.exit(1)

    config = SystemConfig(**json.loads(config_path.read_text(encoding="utf-8")))
    llm = LLMClient(config.base_url, config.api_key, config.default_model)

    # 课前统计
    before = len(load_bank())
    total_imported = 0
    total_skipped = 0
    total_errors = 0

    print_sep()

    for i, file_path in enumerate(files, 1):
        rel = file_path.relative_to(dir_path) if file_path.is_relative_to(dir_path) else file_path.name
        print(f"[{i}/{len(files)}] {rel}", end="", flush=True)

        try:
            # Step 1: 解析文本
            text = await parse_file_text(file_path)
            if not text.strip():
                print("  ⏭️  空文件")
                total_skipped += 1
                continue

            # Step 2: LLM 提取题目
            items = await parse_text_to_questions(text, llm)

            if not items:
                print("  ⏭️  未发现面试题")
                total_skipped += 1
                continue

            # Step 3: 合并入库
            imported = import_parsed(items)

            if imported > 0:
                # 汇总 topic
                topics = set()
                for item in items:
                    if item.get("topic"):
                        topics.add(item["topic"])
                topic_str = ", ".join(sorted(topics)) if topics else "未分类"
                print(f"  ✅ 导入 {imported} 道 ({topic_str})")
                total_imported += imported
            else:
                print("  ⏭️  全部重复")
                total_skipped += 1

        except Exception as e:
            print(f"  ❌ 错误: {e}")
            total_errors += 1

    # 汇总
    after = len(load_bank())

    print_sep()
    print(f"\n📊 汇总")
    print(f"  扫描文件:     {len(files)}")
    print(f"  成功导入:     {total_imported} 道题")
    print(f"  跳过:         {total_skipped} 个文件")
    print(f"  错误:         {total_errors} 个文件")
    print(f"  题库总量:     {before} → {after} 道 (+{after - before})")
    print_sep()


if __name__ == "__main__":
    asyncio.run(main())
