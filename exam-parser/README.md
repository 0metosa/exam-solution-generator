# 高中题目解析生成器 v1.1

上传高中题目截图，自动识别题目、生成答案与详细解析，并在确认后导出 PDF。

## v1.1 更新内容

- 单批最多上传 20 道题，批内题目可全部并行处理。
- 初次生成与单题重新生成共用统一 FIFO 队列，避免多个任务同时提交时无限增加 API 请求。
- 全程序默认最多同时处理 20 道题，可通过 `MAX_CONCURRENT_PROBLEMS` 调整。
- 等待并发名额的题目明确显示“等待处理名额”，开始执行后再显示识题、解题和校验进度。
- 健康检查新增并发上限、正在处理数量和排队数量。
- PDF 编译使用独立后台线程，不占用题目处理名额。
- 保持单题失败隔离和任务持久化，批量并行时某道题失败不会中断其他题目。

## 程序特色与优势

- **从图片到成品的一体化流程**：上传题目截图后，自动完成识题、解题、预览确认和 PDF 导出。
- **多题高效并行**：单批最多 20 道题可同时处理，显著缩短整份练习或试卷的等待时间。
- **可靠的全局并发保护**：多个任务共享统一 FIFO 队列，在提升速度的同时控制 API 请求压力，减少限流和集中重试。
- **逐题可见进度**：每道题独立显示等待、识题、解题、校验、成功或失败状态，问题定位更直观。
- **失败相互隔离**：单题失败不会影响同批其他题目，成功结果会被保留，失败题可单独重新生成。
- **针对性纠错**：支持重新识题、重新解题、保留答案重写解析，以及按指定答案生成解析，避免不必要的完整重跑。
- **解析可靠性校验**：自动检查答案、分析、详解结构及 LaTeX 公式格式，发现异常时尝试修复或重新生成。
- **复杂题增强推理**：根据题目特征自动判断难度，复杂题使用更强的推理模式并执行解答自检。
- **本地缓存与持久化**：重复图片可复用已验证解析，任务状态保存在 SQLite 中，应用重启后仍可查询和恢复。
- **专业公式与文档呈现**：前端使用本地 KaTeX 预览公式，最终通过 XeLaTeX 生成排版统一的 PDF。
- **教师保留最终确认权**：生成 PDF 前提供逐题预览，便于检查、修正和确认 AI 解析。

## v1.0 更新内容

- 增加正常生成和单题重新生成的可见进度。
- 重新生成支持重新识题、重新解题、重写解析和按指定答案生成解析。
- 用户可以提供修正说明或指定正确答案。
- 增加答案等价判断，忽略空格、LaTeX 写法及数学表达形式差异。
- 增加解析结构、公式分隔符和 LaTeX 格式校验，异常时自动重新生成。
- 使用本地 KaTeX 资源，减少预览公式乱码和离线加载失败。
- 解析任务及单题状态保存到 SQLite，应用重启后仍可恢复查询。
- DeepSeek V4 Flash 普通题关闭思考模式，复杂题使用高强度思考。
- 复杂题高强度推理正文为空时，自动将推理结果整理为正式解析。
- 移除生成流程中的公开网络搜索，避免低质量网页降低解题正确率。
- 不生成知识点，只输出答案、分析和详解。

## 主要流程

```text
题目图片
  → VLM 识别文字、公式和图形信息
  → 查询本地已验证题库
  → 难度判断
  → DeepSeek V4 Flash 解题
  → 解析结构及公式校验
  → 用户预览、确认或重新生成
  → 导出 PDF
```

## 主要功能

- 支持 PNG、JPG、多图上传和剪贴板粘贴。
- 数学、物理等高中科目解析。
- 每道题独立显示处理阶段、成功或失败状态。
- 单题失败不会中断同批其他题目。
- 支持重新识题、重新解题、保留答案重写解析及指定答案。
- 公式使用 KaTeX 预览，并在生成前进行格式校验。
- 图片指纹缓存与任务状态持久化。
- 预览确认后生成 PDF 解析文档。

## 快速启动

### Windows 快速启动

双击桌面上的“高中题目解析生成器”快捷方式，或运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start_exam_parser.ps1
```

### 命令行启动

```powershell
pip install -r requirements.txt
python run_local.py
```

启动后访问：<http://localhost:8000>

## 环境配置

在项目根目录创建 `.env`：

```env
DEEPSEEK_API_KEY=你的_DeepSeek_API_Key
LLM_MODEL=deepseek-v4-flash
LLM_REASONER_MODEL=deepseek-v4-flash
LLM_BASE_URL=https://api.deepseek.com/v1

DASHSCOPE_API_KEY=你的_DashScope_API_Key
VLM_MODEL=qwen-vl-max
VLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1

# 可选，默认 20
MAX_CONCURRENT_PROBLEMS=20
```

`.env`、上传图片、生成文档、SQLite 运行数据和本地评测资料不会提交到 Git。

## 技术栈

- 后端：FastAPI、Python
- 题目识别：Qwen VL
- 解题模型：DeepSeek V4 Flash
- 数据持久化：SQLite
- 数学等价判断：SymPy
- 公式预览：KaTeX
- 文档生成：XeLaTeX
- 自动测试：pytest

## 项目结构

```text
exam-parser/
├── backend/app/
│   ├── main.py
│   ├── config.py
│   └── services/
│       ├── mineru_service.py
│       ├── llm_service.py
│       ├── pipeline.py
│       ├── formula_service.py
│       ├── answer_equivalence.py
│       ├── task_service.py
│       ├── cache_service.py
│       └── latex_service.py
├── frontend/
│   ├── index.html
│   └── vendor/katex/
├── tests/
├── docs/
├── run_local.py
└── start_exam_parser.ps1
```

## 后端版本信息

- FastAPI 文档：<http://localhost:8000/docs>
- 健康检查：<http://localhost:8000/api/health>

健康检查会返回当前版本号，例如：

```json
{
  "status": "ok",
  "version": "v1.1",
  "latex_available": true,
  "problem_concurrency": {
    "limit": 20,
    "active": 0,
    "waiting": 0
  }
}
```

## 测试

```powershell
python -m pytest -q
```

## 说明

AI 生成的答案和解析仍需教师或用户复核，尤其是图形信息复杂、题目图片不清晰或题干存在识别歧义时。

## License

MIT
