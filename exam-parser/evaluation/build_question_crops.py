"""Build question-only images from rendered source-document pages."""

from __future__ import annotations

from pathlib import Path

from PIL import Image


ROOT = Path(__file__).parent
OUT = ROOT / "questions"


SPECS = {
    "M01": [("render_math/page-1.png", (130, 90, 950, 410))],
    "M02": [("render_math/page-1.png", (130, 750, 950, 1060))],
    "M03": [("render_math/page-3.png", (130, 90, 950, 210))],
    "M04": [("render_math/page-3.png", (130, 565, 950, 650))],
    "M05": [("render_math/page-4.png", (130, 455, 950, 610))],
    "M06": [("render_math/page-4.png", (130, 1225, 950, 1355))],
    "M07": [("render_math/page-5.png", (130, 275, 950, 455))],
    "M08": [
        ("render_math/page-5.png", (130, 1110, 950, 1520)),
        ("render_math/page-6.png", (130, 70, 950, 190)),
    ],
    "M09": [
        ("render_math/page-6.png", (130, 900, 950, 1520)),
        ("render_math/page-7.png", (130, 0, 950, 230)),
    ],
    "M10": [
        ("render_math/page-7.png", (130, 1200, 950, 1520)),
        ("render_math/page-8.png", (130, 0, 950, 1110)),
    ],
    "P01": [("render_physics/page-1.png", (130, 200, 950, 740))],
    "P02": [
        ("render_physics/page-1.png", (130, 1050, 950, 1520)),
        ("render_physics/page-2.png", (130, 0, 950, 235)),
    ],
    "P03": [("render_physics/page-2.png", (130, 540, 950, 1120))],
    "P04": [("render_physics/page-3.png", (130, 350, 950, 835))],
    "P05": [("render_physics/page-4.png", (130, 780, 950, 1015))],
    "P06": [("render_physics/page-5.png", (130, 300, 950, 560))],
    "P07": [("render_physics/page-5.png", (130, 700, 950, 1180))],
    "P08": [
        ("render_physics/page-6.png", (130, 330, 950, 1520)),
        ("render_physics/page-7.png", (130, 0, 950, 350)),
    ],
    "P09": [("render_physics/page-8.png", (130, 680, 950, 840))],
    "P10": [
        ("render_physics/page-8.png", (130, 1030, 950, 1520)),
        ("render_physics/page-9.png", (130, 0, 950, 305)),
    ],
}


def stitch(parts: list[Image.Image]) -> Image.Image:
    gap = 24
    width = max(part.width for part in parts)
    height = sum(part.height for part in parts) + gap * (len(parts) - 1)
    output = Image.new("RGB", (width, height), "white")
    y = 0
    for part in parts:
        output.paste(part, (0, y))
        y += part.height + gap
    return output


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for question_id, specs in SPECS.items():
        parts = []
        for relative_path, box in specs:
            with Image.open(ROOT / relative_path) as image:
                parts.append(image.convert("RGB").crop(box))
        output = stitch(parts)
        output.save(OUT / f"{question_id}.png", optimize=True)
        print(question_id, output.size)


if __name__ == "__main__":
    main()
