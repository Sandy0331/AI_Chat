# AI_Chat

基于 FastAPI + DeepSeek + Chroma 的 RAG / Agent 问答服务，支持流式输出、引用溯源、
工具调用容错与会话记忆。

## 功能特性

**1. 流式输出（SSE）**
基于 `text/event-stream` 的 Server-Sent Events，后端 `stream=True` 逐 token 生成，
前端用 `fetch` + `getReader()` 逐字渲染。相比等全部生成完再返回，首字延迟从秒级降到毫秒级            
![流式输出与引用溯源](overtime_demo.gif)

**2. 引用溯源**
入库阶段为每个 chunk 写入 `source` 元数据，检索命中后随答案一起返回来源文件名。
答案下方可看到「【来源】年假规则.md、加班规定.md」，让人能核对模型是否在依据资料说话。

**3. Agent 工具调用容错**
ReAct 循环（Reasoning + Acting），最多 5 步，内置 `get_current_time` 与 `calculate` 两个工具。
工具调用失败时不抛出异常，而是转成结构化错误回灌给模型——模型看到「参数不匹配」会自己
改参数重试；同时保证每个 `tool_call` 都有对应响应，否则 OpenAI 兼容接口直接返回 400。

**4. 会话记忆（Redis 持久化）**
按 `session_id` 隔离的多轮对话，历史存在 Redis List 中，只保留最近 10 条（5 轮），
30 分钟无活动自动过期。服务重启后记忆不丢，多实例部署可共享。

**5. RAG评测集**
内置 15 条评测集，覆盖能答、应拒答、精确引用三类，准确率 93.3%
评测脚本见 `eval.py`，评测结果见  `eval.md`。

**6. 全链路异步 + 并发压测**
路由全部改 `async def`，LLM 调用换 `AsyncOpenAI`，会话存储换 `redis.asyncio`，
向量检索与生成全程不阻塞事件循环。

| 接口 | 串行 10 次 | 并发 10 | 加速比 |
| --- | --- | --- | --- |
| `/chat` | 7.0s | 1.2s | 6.0x |
| `/ask` | 8.4s | 1.4s | 5.9x |
| `/ask_stream` | 5.4s | 1.0s | 5.3x |
| `/agent` | 6.8s | 1.3s | 5.3x |

压测脚本见 `bench.py`，60 并发全部返回 200，无超时。

## 接口列表

| 请求方法  |  URL路径 | 处理函数  |  功能 |  技术 |
|---|---|---|---|---|
| POST  |  /chat    |  chat_api  | 裸模型对话  |  LLM API |
|  GET |  /search | search_api  | 向量语义检索| Embedding + 向量库  |
| POST   | /ask  | ask   |RAG知识库问答 |  检索增强生成 |
|  GET   |  /ask_stream  | ask_stream | 完善RAG知识库问答| SSE流式输出 + 引用溯源|
|  POST  |    /agent   |  agent     | 多步推理  |  Agent |
|  DELETE  | /session/{session_id}| clear_session | 清除指定会话的对话历史 | 上下文管理 |


## 设计取舍

**只存问答对，不存 tool 消息。**
Agent 的中间消息（`tool_calls` / `tool`）必须严格成对出现，一旦历史被截断就可能断裂，
导致上游接口 400。只保留 `user` + `assistant` 两条，既维持了对话连贯，又避免 token 翻倍。

**会话历史用 Redis List，不用 String。**
`RPUSH` 追加、`LRANGE` 读取、`LTRIM -10 -1` 裁剪，正好对应「追加 + 只留最近 N 条」这个需求，
且均为 O(1) 或 O(N=10)。若用 String 存整段 JSON，每次读写都要全量序列化反序列化。

**每次写入都重置 TTL。**
只在创建时设一次过期，会让活跃会话在第 30 分钟突然失忆。每次 `save_turn` 都 `EXPIRE`，
才能实现「连续对话续期，静默 30 分钟才清」。

**检索结果带 source 元数据，而非事后猜。**
在入库阶段就把来源写进 `metadatas`，检索时直接回溯原文档。
这是防幻觉的第二道防线——第一道是 prompt 约束模型「资料中没有就说没有」。

## 项目结构
```
main.py               FastAPI 路由与请求模型 
llm.py                DeepSeek 调用封装（同步 / 流式）
kb.py                 向量库构建与检索（Chroma + bge-small-zh）
tools.py              Agent 工具定义与 safe_run 容错包装
session_store.py      会话历史读写（Redis）
```

## 环境要求
Python 3.12             
FastAPI（Web框架）         
ChromaDb（向量库）       
OpenAI

## 快速开始

```bash
pip install -r requirements.txt
# .env 中配置 DEEPSEEK_API_KEY
uvicorn main:app --reload
```

Redis（会话记忆依赖）：

```bash
docker run -d --name redis-ai -p 6379:6379 redis:7-alpine
```

打开 http://127.0.0.1:8000/docs 可直接调试全部接口。