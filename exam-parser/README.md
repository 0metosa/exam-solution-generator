# 📝 高中题目解析生成器 v0.3

> 上传题目截图 → AI 自动生成带详细解析的 PDF

## ✨ v0.3 更新

| 功能 | 说明 |
|------|------|
| ⚡ **SQLite 缓存** | 图片指纹匹配，相同题第二次 <0.1s（5135x 加速） |
| 🔄 **合并 VLM** | 文字提取+图形检测 → 一次 API，每题 -2s |
| 🚀 **并行处理** | 3 题并发处理，3 题 ≈ 1 题时间 |
| 📐 **KaTeX 渲染** | 替代 MathJax，预览公式渲染快 5-10x |
| 👁 **预览确认** | 每题单独查看 + 🔄 重新生成 + ✅ 确认后生成 PDF |
| 🗃 **题库持久化** | 处理过的题自动缓存，越用越快 |

## 🚀 快速开始

```bash
pip install -r requirements.txt
# 编辑 .env 填入 API Key
python run_local.py
# http://localhost:8000
```

## 🏗 架构

```
截图 → 缓存检查 ⚡ → qwen-vl-max (文字+图形合并) → 知识库 → 百度搜索
                    → 难度判定 → flash/reasoner → 预览确认 → PDF
```

| 步骤 | 技术 |
|------|------|
| 缓存 | SQLite 图片指纹（SHA256） |
| 文字+图形 | qwen-vl-max（合并单次调用） |
| 知识库 | 194 题标准答案 (KW+表达式匹配) |
| 搜索 | 百度 HTML 解析 (教育站点评分) |
| 解题 | v4-flash (基础) / reasoner (压轴) |
| 预览 | KaTeX 实时公式渲染 |
| PDF | XeLaTeX + graphicx 原图嵌入 |

## 📊 性能

| 场景 | v0.2 | v0.3 |
|------|------|------|
| 单题（首次） | ~20s | **~18s** |
| 单题（缓存） | ~20s | **<0.1s** ⚡ |
| 3 题试卷 | ~60s | **~22s** 🚀 |
| 10 题试卷 | ~200s | **~72s** |

## 💰 费用

| 题型 | 模型 | 耗时 | 费用 |
|------|------|------|------|
| 基础题 (~70%) | v4-flash | ~15s | ¥0.008 |
| 压轴题 (~30%) | reasoner | ~40s | ¥0.05 |
| 缓存命中 | SQLite | <0.1s | ¥0 |
| **加权平均** | | **~23s→缓存<0.1s** | **¥0.02→缓存¥0** |

## 🗺 路线图

| 功能 | 来源 | 状态 |
|------|------|------|
| exam-zh 宏包 | MathBank | 计划中 |
| TikZ 几何重绘 | MathBank | 计划中 |
| PDF 整卷拆解 | MathBank | 计划中 |
| 多模型分工 | MathBank | 计划中 |

## 📁 项目结构

```
exam-parser/
├── backend/app/
│   ├── main.py              # FastAPI + 并行处理
│   ├── config.py            # 双模型配置
│   └── services/
│       ├── mineru_service.py  # VLM 文字+图形合并提取
│       ├── llm_service.py     # 科目路由 + 难度判定
│       ├── search_service.py  # 百度搜索 + 教育评分
│       ├── latex_service.py   # LaTeX 模板 + PDF
│       ├── pipeline.py        # 缓存→提取→搜索→解题
│       ├── kb_service.py      # 知识库匹配
│       ├── kb_builder.py      # 知识库构建
│       └── cache_service.py   # SQLite 图片指纹缓存
├── data/
│   ├── knowledge_base/      # 194 题标准答案
│   └── cache/               # 题目缓存数据库
├── frontend/index.html      # KaTeX 预览 + 确认生成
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
| MathBank | 题库管理+组卷 | 方向不同（互补） |
| FrogGuaGuaGua/HighSchoolMathematics | LaTeX 题库 | 只有题，不会 AI 解题 |
| **本项目** | **截图→解题→PDF 全闭环** | **端到端 + 缓存加速 + 风格对齐** |

## 📄 License

MIT
