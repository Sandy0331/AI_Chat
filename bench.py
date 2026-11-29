import asyncio, time, httpx

URL = "http://127.0.0.1:8000/agent"
PAYLOAD = {"question": "年假有几天？"}

async def one(c):
    return await c.post(URL, json=PAYLOAD)


async def serial(n):                             # 串行
    async with httpx.AsyncClient(timeout=90) as c:
        t0 = time.time()
        for _ in range(n):
            await one(c)
        return time.time() - t0            # 算出串行时这 n 个请求的总耗时

async def concurrent(n):                      # 并发
    async with httpx.AsyncClient(timeout=90) as c:
        t0 = time.time()
        results = await asyncio.gather(*[one(c) for _ in range(n)])    # 把列表里的 n 个任务一次性、同时（并发）发送给后端的 /chat 接口
        return time.time() - t0, all(r.status_code == 200 for r in results)   # 算出并发时这 n 个请求的总耗时

async def main():
    # 预热：先跑一次，把模型加载和 Chroma 打开的开销消化掉
    async with httpx.AsyncClient(timeout=90) as c:
        await one(c)
    print("预热完成\n")

    t1 = await serial(10)
    print(f"10 串行:   {t1:.2f}s")

    t2, ok = await concurrent(10)
    print(f"10 并发:   {t2:.2f}s  (全部200={ok})")  # 检查这 10 个结果里，是不是每一个的 HTTP 状态码都是 200（成功）。如果全是 200，就打印 True

    t3, ok = await concurrent(60)
    print(f"60 并发:   {t3:.2f}s  (全部200={ok})  ← 这组才区分 async 和线程池")  # 检查这 60 个结果里，是不是每一个的 HTTP 状态码都是 200（成功）。如果全是 200，就打印 True

    print(f"\n10 并发加速比: {t1/t2:.1f}x")

asyncio.run(main())
