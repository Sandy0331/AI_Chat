from idlelib import history

from fastapi import FastAPI
from pydantic import BaseModel
from llm import chat_async, client, stream_chat_async
from fastapi.openapi.docs import get_swagger_ui_html
from kb import collection
from tools import tools, tools_map, safe_run
from session_store import load_session, save_turn, clear_history
import json, time, os
from fastapi.responses import StreamingResponse, FileResponse

# 创建FastAPI实例
app = FastAPI(title="Chat API")

# 定义请求体格式（Pydantic）
class ChatReq(BaseModel):
    question: str
    session_id: str = "default"     # 用于区分不同“聊天主题”或“聊天会话”

"""
   功能：裸模型对话
   技术：LLM API
   实现：创建对话请求 路由接口
"""

@app.post("/chat")
async def chat_api(req: ChatReq):     # 接收前端传过来的 JSON，并自动用ChatReq 模型进行解析和校验
    answer = await chat_async(req.question)    # 调用AI大模型函数，传入问题，得到回复
    return {"answer": answer}

"""
   功能：向量语义检索 
   技术：Embedding + 向量库
   实现：向向量库collection集合提交检索语义最相近的几条资料请求
"""
#   -- --
@app.get("/search")
def search_api(q: str, k: int=2):
    result = collection.query(
        query_texts = [q],
        n_results = k
    )
    docs = result["documents"][0]
    metas = result["metadatas"][0]   # 检索到资料的文本对应的元数据（文件名）
    return docs, metas


"""
   没加引用溯源和SSE流实现版本
   功能：RAG知识库问答 
   技术：检索增强生成
   实现：创建对话请求
        用户提问后先去私有知识库（collect）中去检索语义最相近的几条资料
        后把资料连同用户问题一起传给大模型，让他根据资料去回答，并返回引用溯源         
"""
@app.post("/ask")
async def ask(req: ChatReq):
    # 先检索
    context, metas = search_api(req.question)
   # results = collection.query(query_texts=[req.question], n_results = 2)
   # context = "\n".join(results["documents"][0])
    context_text = "\n\n---\n\n".join(context)
    # 把资料和问题拼进prompt
    resp = await client.chat.completions.create(
        model = "deepseek-chat",
        messages = [
            {"role" : "system",
             "content" : "你是公司助手。只能按照下面的参考资料回答；参考资料中若出现与提问用词不同但指向同一事项的表述（如同义词、俗称、正式名），视为资料中已包含相关内容，必须依据它来回答。'最后一天''返程当天''返回当日'均指同一事项。只有在资料中确实不存在任何相关表述时，才可以使用'资料中未提及'。"},
            {"role" : "user",
             "content" : f"参考资料：\n{context_text}\n\n问题：{req.question}"}
        ]
    )

    sources = [m.get("source", "未知") for m in metas]
    sources = list(dict.fromkeys(sources))  # 去重

    return {"answer" : resp.choices[0].message.content,"context" : context, "sources": sources}

"""
    加了引用溯源和SSE流式输出版本的 RAG问答系统
    SSE流式输出：
        将原有的同步调用模型--将结果一次性完整给到前端，
        改为了取一块数据直接推给前端一块数据，的流式输出方式，做出优化    
"""
@app.post("/ask_stream")
async def ask_stream(req: ChatReq):
    docs, metas = search_api(req.question)
    sources = [m.get("source","未知文档") for m in metas]    # 遍历提取字典中"source"对应的value,并放入列表中，如果没找到放入“未知文档”
    sources = list(dict.fromkeys(sources))                 # 利用字典去重列表，且保持原有顺序
    async def gen():           #  异步生成器，专门负责“一点点往外吐数据”
        async for delta in stream_chat_async(req.question, docs, sources):   # ← 加 async for
            yield f"data: {delta}\n\n"
        yield "data: [DONE]\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")     # 响应格式 SSE流


"""
    文件响应模式接口连接前端浏览器，用于SSE流式输出
"""
@app.get("/")
def serve_frontend():
    # 获取当前 main.py 所在的绝对路径，拼接出 html 的路径
    file_path = os.path.join(os.path.dirname(__file__), "stream_test.http")

    # 返回 HTML 文件
    return FileResponse(file_path, media_type="text/html")


"""
   功能：工具调用 
   技术：Function Calling / Agent
   实现：用户向大模型提问题，大模型检验外部工具库tools中是否有符合这个问题的工具可使用，
        如果没有可以使用的工具，大模型直接作答，并返回结果；
        如果有可以使用的工具，获取该函数名称，调用代码tools_map映射到该工具函数中并传参，
        执行该工具函数，并将执行结果返回给大模型，大模型根据返回结果与外部工具库，
        进行下一轮的思考与行动，从而实现大模型自己决定下一轮做什么的循环
"""
@app.post("/agent")
async def agent(req: ChatReq):
    history = await load_session(req.session_id)     # 读取session_id会话历史列表
    messages = (
        [{"role": "system", "content": "你是助手，需要计算或查时间调用工具，不要自己猜"}]
        + history
        + [{"role": "user", "content": req.question}]
    )

    max_steps = 5                # 防死循环保护
    tool_used = []               # 用列表收集调用了的工具名，便于溯源
    fail_streak = 0              # 连续失败工具调用次数，用于连续失败保护
    for step in range(max_steps):
        # 问大模型要不要调工具，一轮思考 # 非一轮：观察，思考
        resp = await client.chat.completions.create(
            model = "deepseek-chat",
            messages = messages,
            tools = tools            # 把外部工具喂进去
        )
        msg = resp.choices[0].message

        if not msg.tool_calls:               # 决定这轮不调工具，行动
            answer = msg.content or ""        # 大模型没有给出结语时的兜底保护
            await save_turn(req.session_id, req.question, answer)  # 把这轮问答追加到Redis-key历史消息列表

            # 返回最终答复、调用链与推理步数可溯源
            return {"answer": answer, "tool_used": tool_used, "steps": step + 1}

        else:                                  # 决定这轮调工具
            messages.append(msg)               # 把大模型的这轮“决定”放进对话历史
            for call in msg.tool_calls:         # 支持多工具并行调用
                func_tool = call.function.name
                tool_used.append(func_tool)
                try:                                                      # 防止args参数不是合法JSON，""、None、大模型幻觉缺个“{”或者多个“，”
                    args = json.loads(call.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                ok, result = safe_run(func_tool, args)         # 安全的调用执行工具函数，ok反馈是否有错误，行动
                fail_streak = 0 if ok else fail_streak + 1    # 连续失败累计，如果中间成功了清零

                # 下一轮大模型根据这次结果进行决策 -- 将该工具在msg中的id，以及使用该工具后的返回结果加进对话历史
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
            if fail_streak >= 2:       # 连续失败保护
                # 连续失败，防大模型幻觉
                return {"answer": "工具连续调用失败，已中止，请换个说法", "tool_used": tool_used, "steps": step + 1}
    # 超过最大步数还没结束，防大模型幻觉
    return {"answer": "已达到最大推理步数（防死循环保护）", "tool_used": tool_used, "steps": max_steps }


"""
    清理 session_id 对应的历史消息列表接口
"""
@app.delete("/session/{session_id}")
async def clear_session(session_id: str):
    return {"ok": True, "cleared": await clear_history(session_id)}



@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui_html():
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} - Swagger UI",
        swagger_js_url="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js",
        swagger_css_url="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css",
    )