"""Inspect the structure and visible text of source evaluation documents."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from docx import Document


def inspect(path: Path) -> dict:
    doc = Document(path)
    paragraphs = []
    for index, paragraph in enumerate(doc.paragraphs):
        text = paragraph.text.strip()
        if text:
            paragraphs.append({"index": index, "style": paragraph.style.name, "text": text})
    tables = []
    for table_index, table in enumerate(doc.tables):
        rows = []
        for row in table.rows:
            rows.append([cell.text.strip() for cell in row.cells])
        tables.append({"index": table_index, "rows": rows})
    inline_shapes = len(doc.inline_shapes)
    return {
        "source": str(path),
        "paragraph_count": len(doc.paragraphs),
        "nonempty_paragraph_count": len(paragraphs),
        "table_count": len(tables),
        "inline_shape_count": inline_shapes,
        "paragraphs": paragraphs,
        "tables": tables,
    }


def main() -> None:
    for raw_path in sys.argv[1:]:
        path = Path(raw_path)
        output = Path("evaluation") / f"{path.stem}.structure.json"
        output.write_text(json.dumps(inspect(path), ensure_ascii=False, indent=2), encoding="utf-8")
        print(output)


if __name__ == "__main__":
    main()
