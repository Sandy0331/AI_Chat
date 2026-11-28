import os, time
from openai import AsyncOpenAI
from dotenv import load_dotenv


load_dotenv()     # 从 .env 读 key,并加载到项目环境变量中

# 配置客户端
client = AsyncOpenAI(
    api_key = os.getenv("DEEPSEEK_API_KEY"),
    base_url = "https://api.deepseek.com" # DeepSeek 兼容 OpenAI 协议
)

# 定义大模型对话函数（裸模型对话）
async def chat_async(question: str) ->str:
    resp = await client.chat.completions.create(
        model="deepseek-chat",
        messages=[
            {"role": "system", "content": "你是一个乐于助人的助手，回答简洁"},
            {"role": "user", "content": question}
        ],
        temperature=0.7)
    return resp.choices[0].message.content



"""
    SSE流式响应大模型对话
"""
async def stream_chat_async(prompt: str, docs: list, sources: list):

    # 第一步： 先向前端SSE流推引用溯源（不放进LLM中是为了防止大模型幻觉丢失溯源）
    # sources列表转拼接JSON字符串
    yield "【来源】"+ "、".join(sources) + "\n\n"

    # 第二步：再推模型输出
    # docs列表转拼接JSON字符串
    context = "\n".join(docs)

    # 把资料和问题拼进prompt
    stream = await client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system",
                 "content": "你是公司助手。只能按照下面的参考资料回答；如果参考资料里没有相关信息，就回答‘资料中未提及"},
                {"role": "user",
                 "content": f"参考资料：\n{context}\n\n问题：{prompt}"}
            ],
            stream=True        # 关键：打开流式
    )
    async for chunk in stream:                # ← 加 async for
        delta = chunk.choices[0].delta.content    # 逐块取增量文本内容
        if delta:                                 # 必须判空，不然可能为None，或空或报错
            yield delta                           # 取一个往前端推一个

