import redis.asyncio, json, os

r = redis.asyncio.Redis(
    host=os.getenv("REDIS_HOST", "127.0.0.1"),   # 本地跑（不设环境变量）默认走 127.0.0.1，容器里由 compose 注入 `REDIS_HOST=redis`
    port=int(os.getenv("REDIS_PORT", 6379)),
    db=0,
    decode_responses=True)

HISTORY_LIMIT = 10  # 保留最近 10 条（5轮）
SESSION_TTL = 1800  # 30分钟不活跃过期

def _key(sid: str) -> str:
    return f"session:{sid}:history"

async def load_session(sid: str):
    raw = await r.lrange(_key(sid), -HISTORY_LIMIT, -1)   # 取出来的是列表，列表中包含字符串
    return [json.loads(x) for x in raw]   # 转字典存列表

async def save_turn(sid: str, question: str, answer: str):
    key = _key(sid)
    await r.rpush(key,json.dumps({"role": "user", "content": question }, ensure_ascii = False))  # 字典转字符串
    await r.rpush(key,json.dumps({"role": "assistant","content": answer}, ensure_ascii = False))   # 先存进去，再截取最近10条
    await r.ltrim(key, -HISTORY_LIMIT, -1)   # 裁剪最新10条
    await r.expire(key, SESSION_TTL)        # 设置过期时间

async def clear_history(sid: str) ->bool:
    return await r.delete(_key(sid)) > 0   # 返回的是成功删除的数量

