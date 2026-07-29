# 📝 高中题目解析生成器 v0.2

> 上传题目截图 → AI 自动生成带详细解析的 PDF

## ✨ v0.2 更新

| 功能 | 说明 |
|------|------|
| 🔍 **百度搜索增强** | 直连百度 HTML 解析，教育站点优先，搜索结果质量大幅提升 |
| 🧠 **难度自动路由** | 基础题用 v4-flash（快），压轴题自动切 deepseek-reasoner（准） |
| 📚 **本地知识库** | 从 37 份答案文档学习推理风格，"由...得...则...故..." 链式推导 |
| 🎨 **推理风格优化** | 答案极其简洁，详解无冗余，禁止"综上所述"等套话 |
| ⚡ **物理专属优化** | 正方向/量纲/单位检查，牛顿定律→公式→代入→结果 |
| 🖼 **原图嵌入 PDF** | 题目区直接显示上传的截图，不再用 VLM 提取文字 |
| 📋 **Ctrl+V 粘贴** | 支持多次追加，Set 去重 |
| 🔧 **零外部依赖** | 内置线程队列替代 Celery/Redis |

## ✨ 功能

- 📤 **截图即用** — 拖拽/点击/Ctrl+V 上传题目图片
- 🔍 **搜索增强** — 百度 + 知识库双重参考
- 🤖 **三段式解析** — 【答案】→【分析】→【详解】灰底排版
- 📄 **专业 PDF** — XeLaTeX 编译，原图嵌入
- 🌐 **Web 界面** — 实时进度、一键下载

## 🚀 快速开始

```bash
pip install -r requirements.txt
# 编辑 .env 填入 API Key
python run_local.py
# http://localhost:8000
```

## 🏗 架构

```
截图 → qwen-vl-max → 知识库匹配 → 百度搜索 → 难度判定 → flash/reasoner → PDF
```

| 步骤 | 技术 |
|------|------|
| 文字提取 | qwen-vl-max |
| 知识库 | 194 题标准答案 (KW+表达式匹配) |
| 搜索 | 百度 HTML 解析 (教育站点评分) |
| 解题 | deepseek-v4-flash (基础) / deepseek-reasoner (压轴) |
| PDF | XeLaTeX + graphicx 原图嵌入 |

## 📊 费用

| 题型 | 模型 | 每题耗时 | 每题费用 |
|------|------|------|------|
| 基础题 (~70%) | v4-flash | ~15s | ¥0.008 |
| 压轴题 (~30%) | reasoner | ~40s | ¥0.05 |
| **加权平均** | | **~23s** | **¥0.02** |

## 📁 项目结构

```
exam-parser/
├── backend/app/
│   ├── main.py              # FastAPI Web 服务
│   ├── config.py            # 配置
│   └── services/
│       ├── mineru_service.py  # 文字提取
│       ├── llm_service.py     # LLM 解题 + 难度路由
│       ├── search_service.py  # 百度搜索 + 教育评分
│       ├── latex_service.py   # LaTeX 模板 + PDF
│       ├── pipeline.py        # 管道编排
│       ├── kb_service.py      # 知识库匹配
│       └── kb_builder.py      # 知识库构建
├── data/knowledge_base/     # 194 题标准答案
├── frontend/index.html      # Web 上传界面
├── docs/                    # 设计文档
└── run_local.py             # 一键启动
```

## 🔧 环境要求

- Python 3.11+
- MiKTeX
- DeepSeek API Key + DashScope API Key

## 🆚 差异化

| 项目 | 能力 | 差距 |
|------|------|------|
| Photomath / 作业帮 | 拍照搜题 | 商业闭源，不生成风格化解析 PDF |
| FrogGuaGuaGua/HighSchoolMathematics | LaTeX 题库 | 只有题，不会 AI 解题 |
| DeepSeek-Math | 数学答案提取 | 能力组件，非产品 |
| qba-js | 题库格式转换 | 只做解析，不生成答案 |
| **本项目** | **截图→解题→PDF 全闭环** | **端到端 + 知识库学习 + 风格对齐** |

## 📄 License

MIT
