# ADR-007: LaTeX PDF 输出模板规范

**状态**: 已采纳  
**日期**: 2026-07-29  
**决策者**: 用户 + Hermes Agent

## 背景

输出文档需要满足：
- PDF 格式
- 数学公式原生渲染
- 排版专业整齐
- 全科目通用
- 每道题三段式：题目原文 + 答案 + 详细解析

## 决策

### LaTeX 模板

```latex
\documentclass[12pt,a4paper]{ctexart}
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{geometry}
\usepackage{enumitem}
\usepackage{xcolor}
\usepackage{fancyhdr}

\geometry{margin=2.5cm}
\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{高中题目解析}
\fancyhead[R]{\today}
\fancyfoot[C]{\thepage}

% 定制环境
\newenvironment{problem}
  {\begin{quote}\bfseries\large}
  {\end{quote}}

\newenvironment{answer}
  {\begin{quote}\color{blue}}
  {\end{quote}}

\newenvironment{solution}
  {\begin{quote}\color{black!70}}
  {\end{quote}}

\begin{document}

\title{试卷解析}
\author{自动生成}
\maketitle

% -- 每题一个 section --
\section*{题 1}
\begin{problem}
  题目原文...
\end{problem}
\begin{answer}
  \boxed{\text{答案}}
\end{answer}
\begin{solution}
  解析步骤...
\end{solution}

\end{document}
```

### 编译命令

```bash
xelatex -interaction=nonstopmode output.tex
```

使用 XeLaTeX（而非 pdfLaTeX）以更好支持中文字体。

### LLM 输出格式约束

LLM 的 System Prompt 中明确要求输出 LaTeX 格式：

```
你的输出将直接嵌入 LaTeX 模板。请遵守：
1. 数学公式用 $...$（行内）或 $$...$$（行间）
2. 化学方程式用 \ce{...}（需 mhchem 包）
3. 表格用 tabular 环境
4. 不要输出 markdown 格式
5. 答案用 \boxed{...} 包裹
```

## 后果

### 正面
- 渲染质量极高，公式美观
- 模板固定，所有输出一致
- 页码、页眉自动生成

### 负面
- 部署需要 TeX Live（~2GB）
- 编译错误时不易调试
- 图形/图像无法直接嵌入（需预转换为 eps/png）

### 缓解措施
- Docker 镜像预装 TeX Live
- LaTeX 编译错误日志捕获 + 自动重试（替换问题字符）
- 如需嵌入原题图片，使用 `\includegraphics`
