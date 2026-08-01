# 术语表 (Glossary) — v2

## 业务域术语

| 术语 | 英文 | 定义 |
|------|------|------|
| **截图上传** | Screenshot Upload | 老师将试卷中每道题手动截图为独立图片后上传。替代了 v1 的自动切题方案 |
| **解析** | Solution / Analysis | 单道题目的结构化解答，由简洁答案、方法分析和详细解答组成，不包含知识点标注 |
| **三段式** | Three-section Format | 输出格式：题目原文 → 答案 → 详细解析。每道题独立成块 |
| **文字题** | Text-only Problem | 不含图形/图表的纯文字+公式题目，走 MinerU 路径 |
| **图表题** | Diagram Problem | 含几何图、函数图、电路图等的题目，需要 VLM 视觉理解 |

## 技术术语

| 术语 | 英文 | 定义 |
|------|------|------|
| **MinerU** | MinerU (magic-pdf) | 开源文档解析工具，擅长从 PDF/图片中提取结构化文本和 LaTeX 公式。由上海 AI Lab (OpenDataLab) 开发 |
| **VLM** | Vision Language Model | 视觉语言模型，能同时理解图像和文本。本项目用于理解含图表的题目（GPT-4V / Claude Vision / Qwen-VL） |
| **LLM** | Large Language Model | 大语言模型。本项目用于根据题目文本 + 搜索结果生成解题解析 |
| **Bing Search API** | Bing Web Search API v7 | 微软搜索 API，免费层 1000次/月。用于搜索题目相关的网页和解析 |
| **LaTeX** | LaTeX | 专业排版系统，擅长数学公式渲染。本项目用 XeLaTeX 编译输出 PDF |
| **XeLaTeX** | XeLaTeX | LaTeX 的现代变体，原生支持 Unicode 和中文字体 |
| **Celery** | Celery | Python 分布式任务队列，用于异步并行处理题目解析 |
| **Redis** | Redis | 内存数据库，用作 Celery 消息代理和 WebSocket Pub/Sub |
| **WebSocket** | WebSocket | 全双工通信协议，用于后端向前端实时推送处理进度 |
| **Playwright** | Playwright | 浏览器自动化框架。v1 核心组件，v2 已弃用（仅验证 1 中用于测试反爬） |

## 系统组件

| 术语 | 定义 |
|------|------|
| **FastAPI 后端** | Python Web 框架，处理图片上传、任务调度、状态查询、PDF 下载 |
| **Celery Worker** | 执行实际处理：MinerU 文字提取、VLM 图表理解、Bing 搜索、LLM 解题生成 |
| **LaTeX 编译器** | Docker 容器中的 TeX Live，将 .tex 模板编译为 PDF |
| **前端 Web 应用** | 用户界面：批量上传题目截图、查看实时进度、下载 PDF |

## 数据流术语

| 术语 | 定义 |
|------|------|
| **题目图片** | 老师手动截图的单道题图片（PNG/JPG），输入单元 |
| **结构化文本** | MinerU 从题目图片中提取的文字 + LaTeX 公式，发送给 LLM |
| **图形描述** | VLM 对题目中图表的口头描述，补充 MinerU 无法提取的视觉信息 |
| **搜索摘要** | Bing Search API 返回的相关网页片段，作为 LLM 解题的参考资料 |
| **输出 PDF** | XeLaTeX 编译的三段式解析文档，最终交付物 |
| **task_id** | 每批上传任务的唯一标识符，用于查询状态和下载结果 |

## 弃用术语（v1 → v2）

| v1 术语 | 弃用原因 |
|------|------|
| 组卷 | v2 不再使用组卷网 |
| 组卷网 (zujuan.xkw.com) | v2 不再依赖任何题库网站 |
| zujuan.asia（试卷解析网） | v2 不再使用 |
| 图片搜题（组卷网功能） | v2 改为 LLM 解题 |
| Cookie 注入 | v2 无浏览器自动化 |
| 反爬保护 | v2 不涉及 |
| PDF 打印导出 | v2 改为 LaTeX 编译 |
