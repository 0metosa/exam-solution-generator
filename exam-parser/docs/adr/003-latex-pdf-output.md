# ADR-003: LaTeX PDF 输出（替代浏览器打印导出）

**状态**: 已采纳（v2 修订）  
**日期**: 2026-07-29（原始）/ 2026-07-29（v2 修订）  
**决策者**: 用户 + Hermes Agent  
**取代**: ADR-003 v1（组卷网直接 PDF 打印导出）

## 背景

v1 方案通过 Playwright 在组卷网展开隐藏答案后打印 PDF。v2 架构放弃浏览器自动化，需要全新的输出方案。

用户要求：
- PDF 格式
- 数学公式原生渲染
- 排版专业整齐
- 全科目通用

## 决策

**采用 LaTeX 模板 → PDF 编译输出**。

### 模板结构：三段式

```latex
\section*{题 1}
\begin{problem}
  % 题目原文（由 MinerU 提取的文本 + LaTeX 公式）
\end{problem}

\begin{answer}
  % 最终答案
\end{answer}

\begin{solution}
  % 详细解析（分步推导、知识点说明）
\end{solution}
```

### 技术实现

1. 后端用 Python 生成 `.tex` 源文件
2. 调用 `pdflatex` / `xelatex` 编译为 PDF
3. 模板使用 `ctex` 宏包支持中文
4. 数学公式用 `amsmath` 包渲染
5. 统一字体、页边距、行距

## 后果

### 正面
- 数学公式渲染质量最高
- 排版美观专业
- 模板化：所有输出格式完全一致
- 可定制页眉页脚、水印等

### 负面
- 需要安装 LaTeX 发行版（如 TeX Live / MiKTeX）
- LaTeX 编译较慢（每份文档几秒）
- LaTeX 特殊字符需要转义
- 教师不能直接编辑 PDF（如需修改需回到原文档）

### 缓解措施
- Docker 化部署，预装 TeX Live
- 对 LLM 输出做 LaTeX 转义预处理
- 模板中预留"教师批注区"方便后续手写
