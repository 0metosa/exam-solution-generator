# 📝 高中题目解析生成器 v0.1

> 上传题目截图 → AI 自动生成带详细解析的 PDF

## ✨ 功能

- 📤 **截图即用** — 上传题目图片，无需手动输入文字
- 🔍 **搜索增强** — 百度搜索找原题做参考，提高准确率
- 🤖 **三段式解析** — 【答案】→【分析】→【详解】灰底排版
- 📄 **专业 PDF** — XeLaTeX 编译，数学公式原生渲染
- 🌐 **Web 界面** — 拖拽上传、实时进度、一键下载

![效果预览](preview.png)

## 🚀 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置 API Key（编辑 .env）
DEEPSEEK_API_KEY=sk-your-key
VLM_API_KEY=sk-your-dashscope-key

# 3. 安装 XeLaTeX（Windows）
winget install MiKTeX.MiKTeX

# 4. 启动
python run_local.py

# 5. 打开浏览器
# http://localhost:8000
```

## 🏗 技术架构

```
题目截图 → qwen-vl-max 提取文字 → 百度搜索 → deepseek-v4-flash 解题 → XeLaTeX PDF
```

| 步骤 | 技术 | 说明 |
|------|------|------|
| 文字提取 | qwen-vl-max (DashScope) | 看图识别题目文字和公式 |
| 搜索增强 | 百度搜索 | 找原题解析做参考 |
| AI 解题 | deepseek-v4-flash | 生成答案/分析/详解 |
| PDF 输出 | XeLaTeX (MiKTeX) | 专业排版，数学公式渲染 |

## 📊 费用

| 模型 | 每题费用 |
|------|---------|
| qwen-vl-max（文字提取） | ≈ ¥0.005 |
| deepseek-v4-flash（解题） | ≈ ¥0.003 |
| **合计** | **≈ ¥0.008/题** |

一份 20 题试卷约 ¥0.16，耗时约 5 分钟。

## 📁 项目结构

```
exam-parser/
├── backend/app/
│   ├── main.py              # FastAPI Web 服务
│   ├── config.py            # 配置
│   └── services/
│       ├── mineru_service.py  # 文字提取（VLM/PyMuPDF）
│       ├── llm_service.py     # LLM 解题
│       ├── search_service.py  # 百度/Bing 搜索
│       ├── latex_service.py   # LaTeX 模板 + PDF 编译
│       └── pipeline.py        # 管道编排
├── frontend/
│   └── index.html           # Web 上传界面
├── docs/                    # 设计文档 (ADR + 术语表)
├── run_local.py             # 一键启动脚本
└── requirements.txt
```

## 🔧 环境要求

- Python 3.11+
- MiKTeX（PDF 编译）
- DeepSeek API Key
- DashScope API Key（qwen-vl-max）

## 📄 License

MIT
