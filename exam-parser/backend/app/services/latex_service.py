"""LaTeX template and PDF compilation service."""

import os
import subprocess
import tempfile
import uuid
from pathlib import Path


LATEX_TEMPLATE = r"""\documentclass[12pt,a4paper]{ctexart}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage[version=4]{mhchem}
\usepackage{geometry}
\usepackage{enumitem}
\usepackage{xcolor}
\usepackage{tcolorbox}
\tcbuselibrary{breakable,skins}

\geometry{margin=2.5cm}
\pagestyle{plain}

% Gray-background boxes for answer/analysis/detail
\newtcolorbox{graybox}{
  colback=black!8!white,
  colframe=black!30!white,
  boxrule=0.5pt,
  arc=3pt,
  left=10pt, right=10pt, top=8pt, bottom=8pt,
  before skip=8pt, after skip=8pt,
  breakable
}

% Problem text (no background, just larger)
\newenvironment{problemblock}
  {\begin{quote}\bfseries\large}
  {\end{quote}\vspace{0.3cm}}

\newcommand{\problemtitle}[1]{\section*{第 #1 题}}

\begin{document}

TITLE_LINE

PROBLEMS_CONTENT

\end{document}
"""

PROBLEM_TEMPLATE = r"""
\problemtitle{NUMBER}

\begin{problemblock}
PROBLEM_TEXT
\end{problemblock}

\begin{graybox}
\textbf{【答案】} ANSWER_TEXT
\end{graybox}

\begin{graybox}
\textbf{【分析】} ANALYSIS_TEXT
\end{graybox}

\begin{graybox}
\textbf{【详解】}

SOLUTION_TEXT
\end{graybox}

\vspace{0.3cm}
\hrule
"""


def generate_latex(
    problems: list[dict],
    title: str = "试卷解析",
    subject: str = "",
) -> str:
    """Generate LaTeX document from solved problems."""
    paper_title = f"高中{subject} · {title}" if subject else title

    problem_blocks = []
    for i, p in enumerate(problems, 1):
        problem_text = _escape_latex(p.get("problem_text", ""))
        answer_text = _escape_latex(p.get("answer", ""))
        analysis_text = _escape_latex(p.get("analysis", ""))
        solution_text = _escape_latex(p.get("solution", ""))

        block = PROBLEM_TEMPLATE.replace("NUMBER", str(i))
        block = block.replace("PROBLEM_TEXT", problem_text)
        block = block.replace("ANSWER_TEXT", answer_text)
        block = block.replace("ANALYSIS_TEXT", analysis_text)
        block = block.replace("SOLUTION_TEXT", solution_text)
        problem_blocks.append(block)

    doc = LATEX_TEMPLATE.replace("PAPER_TITLE", paper_title)
    title_line = f"\\begin{{center}}{{\\LARGE\\bfseries {paper_title}}}\\end{{center}}\\vspace{{0.5cm}}" if title else ""
    doc = doc.replace("TITLE_LINE", title_line)
    doc = doc.replace("PROBLEMS_CONTENT", "\n".join(problem_blocks))
    return doc


def compile_pdf(latex_source: str, output_dir: str) -> str:
    """Compile LaTeX to PDF using xelatex."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    job_id = uuid.uuid4().hex[:8]
    tex_path = output_dir / f"output_{job_id}.tex"
    tex_path.write_text(latex_source, encoding="utf-8")

    # Ensure MiKTeX on PATH (Windows)
    import platform
    if platform.system() == "Windows":
        miktex_paths = [
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\MiKTeX\miktex\bin\x64"),
            os.path.expandvars(r"%PROGRAMFILES%\MiKTeX\miktex\bin\x64"),
        ]
        for mp in miktex_paths:
            if os.path.isdir(mp):
                os.environ["PATH"] = mp + os.pathsep + os.environ.get("PATH", "")

    for _ in range(2):
        result = subprocess.run(
            ["xelatex", "-interaction=nonstopmode", "-output-directory",
             str(output_dir), str(tex_path)],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode != 0:
            log_path = output_dir / f"latex_error_{job_id}.log"
            log_path.write_text(result.stderr[-5000:], encoding="utf-8")

    pdf_path = output_dir / f"output_{job_id}.pdf"
    if pdf_path.exists():
        for ext in [".aux", ".log", ".out", ".tex"]:
            aux = output_dir / f"output_{job_id}{ext}"
            if aux.exists():
                aux.unlink()
        return str(pdf_path)
    else:
        raise RuntimeError(
            f"LaTeX compilation failed. Check {output_dir}/latex_error_{job_id}.log"
        )


def _escape_latex(text: str) -> str:
    """Escape special LaTeX characters, preserve math mode and commands."""
    if not text:
        return ""

    import re
    parts = re.split(r'(\$\$?.*?\$\$?)', text, flags=re.DOTALL)

    result = []
    for part in parts:
        if part.startswith("$"):
            result.append(part)
        else:
            for char, replacement in [
                ("&", "\\&"), ("%", "\\%"), ("#", "\\#"),
                ("_", "\\_"), ("~", "\\textasciitilde{}"),
                ("^", "\\textasciicircum{}"),
            ]:
                part = part.replace(char, replacement)
            # Protect LaTeX commands
            import re as _re
            protected = {}
            counter = [0]
            def _protect(m):
                key = f'__LATEX_PROTECTED_{counter[0]}__'
                counter[0] += 1
                protected[key] = m.group(0)
                return key
            part = _re.sub(r'\\[a-zA-Z]+\{[^{}]*\}', _protect, part)
            part = part.replace('{', '\\{').replace('}', '\\}')
            for key, val in protected.items():
                part = part.replace(key, val)
            result.append(part)

    return "".join(result)


def check_latex_available() -> bool:
    """Check if xelatex is installed."""
    try:
        subprocess.run(["xelatex", "--version"], capture_output=True, timeout=5)
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
