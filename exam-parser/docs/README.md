# 高中题目解析生成器 — 设计文档 v2

> 老师上传题目截图 → AI 搜索 + 解题 → 输出专业 LaTeX PDF 解析文档。

## 核心流程

```
老师手动截单题图 → 批量上传
    │
    ├─ 文字题 → MinerU 提取文字+公式 → Bing 搜索 → LLM 解题
    ├─ 图表题 → VLM 理解图形 → + MinerU 文字 → Bing 搜索 → LLM 解题
    │
    └─ 所有题完成后 → 合并 → LaTeX 模板 → 编译 PDF → 下载
```

所有 N 道题**并行处理**，20 题试卷约 1-3 分钟完成。

## 架构决策记录 (ADR)

| 编号 | 标题 | 状态 |
|------|------|------|
| [ADR-001](adr/001-manual-screenshot-upload.md) | 用户手动截图上传 | ✅ v2 已采纳 |
| [ADR-002](adr/002-llm-search-api-architecture.md) | LLM + Bing Search API 架构 | ✅ v2 已采纳 |
| [ADR-003](adr/003-latex-pdf-output.md) | LaTeX PDF 输出 | ✅ v2 已采纳 |
| [ADR-004](adr/004-mineru-vlm-layered-processing.md) | MinerU/VLM 分层处理 + LLM 生成 | ✅ v2 已采纳 |
| [ADR-005](adr/005-async-parallel-task-queue.md) | 异步并行任务架构 | ✅ v2 已采纳 |
| [ADR-006](adr/006-mineru-vlm-layering-detail.md) | MinerU 与 VLM 分层解析细节 | ✅ 已采纳 |
| [ADR-007](adr/007-latex-template-spec.md) | LaTeX PDF 输出模板规范 | ✅ 已采纳 |

## 术语表

见 [glossary.md](glossary.md)

## 技术栈

| 层级 | 技术 |
|------|------|
| **前端** | React / Vue（待定） |
| **后端** | Python FastAPI |
| **异步** | Celery + Redis |
| **文字提取** | MinerU (magic-pdf) |
| **图表理解** | VLM（GPT-4V / Claude Vision / Qwen-VL） |
| **网络搜索** | Bing Search API v7 |
| **解题生成** | LLM（DeepSeek / GPT） |
| **PDF 输出** | XeLaTeX + 定制模板 |
| **实时通信** | WebSocket |
| **部署** | Docker（含 TeX Live） |

## v1 → v2 变更摘要

| v1 | v2 | 原因 |
|----|-----|------|
| VLM 自动切题 | 老师手动截图 | 更精确，消除系统脆弱点 |
| Playwright 浏览器自动化 | LLM + Bing Search API | 更轻量、可扩展、免维护 |
| 组卷网搜题 | 网络搜索 + LLM 解题 | 不依赖任何题库网站 |
| zujuan.asia 解析 | LaTeX 编译输出 | 免费、自主可控 |
| 串行处理 | 全并行处理 | 大幅缩短等待时间 |
| 输出 DOCX/打印 PDF | LaTeX PDF（三段式） | 公式渲染专业、格式统一 |

## 已验证项

| 验证项 | 结果 |
|------|------|
| ✅ Playwright + 系统 Chrome 可绕过组卷网 JS 反爬 | 通过。headless=False + `--disable-blink-features=AutomationControlled` |
| ✅ 组卷网存在图片搜题功能 | 确认。搜索框支持拖拽图片，有 file input |

## 待验证项

1. **MinerU 对高中题目图片的提取准确率**（尤其公式和化学方程式）
2. **Bing Search API 对中文题目搜索的命中率**
3. **LLM 解题质量**（对比官方解析）
4. **LaTeX 编译稳定性**（特殊字符、长文档）
