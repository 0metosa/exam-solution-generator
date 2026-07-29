"""Knowledge base builder: parse 答案 .docx files into structured problem entries."""

import os
import re
import json
import glob
from pathlib import Path
from docx import Document


def parse_docx(filepath: str) -> list[dict]:
    """Parse a .docx answer file into a list of problem dicts."""
    doc = Document(filepath)
    problems = []
    current = None
    current_section = None
    sections = {"【答案】": "answer", "【分析】": "analysis", "【详解】": "solution",
                "【点睛】": "tips", "【解析】": "solution"}

    for p in doc.paragraphs:
        text = p.text.strip()

        # Skip title lines (dates, headers) and empty lines
        if not text or re.match(r'^\d{4}年', text) or text == '数学作业' or text == '物理作业':
            continue

        # Detect new problem: numbered lines like "1．", "2.", "1.", etc.
        if re.match(r'^\d+[\.\．\、]', text):
            if current and current.get("problem"):
                problems.append(current)
            current = {"problem": text, "answer": "", "analysis": "", "solution": "", "tips": ""}
            current_section = None
            continue

        # Detect section headers
        is_section = False
        for tag, key in sections.items():
            if text.startswith(tag):
                current_section = key
                # Extract content after the tag
                content = text[len(tag):].strip()
                if current and content:
                    current[current_section] += content + "\n"
                is_section = True
                break

        # If not a section header, append to current section
        if not is_section and current and current_section:
            current[current_section] += text + "\n"

    # Don't forget the last problem
    if current and current.get("problem"):
        problems.append(current)

    # Clean up whitespace
    for p in problems:
        for key in p:
            if isinstance(p[key], str):
                p[key] = p[key].strip()

    return problems


def build_knowledge_base(dirs: list[str], output_path: str = "data/knowledge_base/problems.json"):
    """Parse all .docx files in given directories and build the knowledge base."""
    all_problems = []

    for d in dirs:
        pattern = os.path.join(d, "*答案*.docx")
        for filepath in glob.glob(pattern):
            if os.path.basename(filepath).startswith("~$"):
                continue
            try:
                problems = parse_docx(filepath)
                filename = os.path.basename(filepath)
                # Detect subject from path
                subject = "数学" if "数学" in d else "物理" if "物理" in d else ""
                for p in problems:
                    p["source"] = filename
                    p["subject"] = subject
                all_problems.extend(problems)
                print(f"  {filename}: {len(problems)} 题")
            except Exception as e:
                print(f"  ⚠️ {filename}: {e}")

    # Save
    output_dir = os.path.dirname(output_path)
    os.makedirs(output_dir, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(all_problems, f, ensure_ascii=False, indent=2)

    print(f"\n总计: {len(all_problems)} 题 → {output_path}")

    # Stats
    math_count = sum(1 for p in all_problems if p["subject"] == "数学")
    phy_count = sum(1 for p in all_problems if p["subject"] == "物理")
    print(f"  数学: {math_count} 题, 物理: {phy_count} 题")

    return all_problems


if __name__ == "__main__":
    dirs = [
        r"C:\Users\Lenovo\Desktop\乐考\数学（逻辑思维）",
        r"C:\Users\Lenovo\Desktop\乐考\物理（科学技术）",
    ]
    build_knowledge_base(dirs)
