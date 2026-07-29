# ADR-005: 异步并行任务架构（v2 修订）

**状态**: 已采纳（v2 修订）  
**日期**: 2026-07-29（原始）/ 2026-07-29（v2 修订）  
**决策者**: Hermes Agent（用户授权选最优方案）  
**取代**: ADR-005 v1（Celery + Redis + WebSocket）

## 背景

v2 架构的核心变化：**纯 API 调用，无浏览器自动化**。这使并行处理变得简单：

- 每道题的处理不依赖共享状态（无需共享浏览器实例）
- 所有操作都是 HTTP 调用（MinerU、Bing Search、LLM）
- 20 道题可以完全并行

用户明确要求：**多题并行 + 每题多源搜索**。

## 决策

**采用 Celery + Redis + WebSocket，增加并行处理层**。

### 架构（v2 更新）

```
Frontend (React/Vue) ←→ FastAPI ←→ Celery Worker Pool ←→ Redis
         ↕ WebSocket           ↕ HTTP calls (parallel)
    进度推送              MinerU / VLM / Bing / LLM
```

### 并行策略

```
上传 N 张题目图片
    │
    ├─ 创建 1 个 Celery 任务组（group）
    │
    ├─ N 个子任务并行执行：
    │   ├─ 分类判断（文字题/图表题）
    │   ├─ 文字提取（MinerU 或 VLM）
    │   ├─ Bing 搜索（多关键词并行）
    │   └─ LLM 解题生成
    │
    └─ 所有子任务完成后 → 合并结果 → 生成 LaTeX → 编译 PDF
```

### 并发控制

| 参数 | 值 | 说明 |
|------|-----|------|
| Celery Worker 数量 | 4-8 | 每个 Worker 可同时处理多道题 |
| 每题 HTTP 并发 | 3-5 | 多个搜索词并行请求 |
| Bing API QPS 限制 | 3/s（免费层） | 需做速率限制 |
| LLM API 并发 | 取决于 provider | DeepSeek 通常无严格限制 |

### 进度消息（v2 更新）

```json
{
  "task_id": "abc123",
  "current": 5,
  "total": 20,
  "status": "searching|extracting|generating|compiling",
  "detail": "正在搜索第 5/20 题..."
}
```

## 后果

### 正面
- 20 题试卷处理时间从 10-20 分钟降至 1-3 分钟
- 纯 API 调用，可轻松水平扩展
- 无浏览器资源竞争

### 负面
- Bing API 免费层速率限制需处理
- LLM API 并发过高可能触发限流
- 并行任务失败需要部分重试机制

### 缓解措施
- 实现 API 调用速率限制器（Token Bucket）
- 子任务失败不影响其他任务，最后汇总时标记失败题
- 支持只重试失败的题目
