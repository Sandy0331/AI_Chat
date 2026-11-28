import asyncio, time, httpx

async def main():
    async with httpx.AsyncClient(timeout=60) as c:
        t0 = time.time()
        tasks = [                                                        # 生成了 10 个 POST 请求任务
            c.delete(f"http://127.0.0.1:8000/session/test{i}")
       #    c.post("http://127.0.0.1:8000/chat",
       #           json={"question": f"请简单介绍一下第 {i} 号主题"})
            for i in range(10)
        ]
        results = await asyncio.gather(*tasks)   # 把列表里的 10 个任务一次性、同时（并发）发送给后端的 /chat 接口
        print(f"10 并发耗时: {time.time() - t0:.2f}s")            # 算出这 10 个请求的总耗时
        print(f"全部 200: {all(r.status_code == 200 for r in results)}")   # 检查这 10 个结果里，是不是每一个的 HTTP 状态码都是 200（成功）。如果全是 200，就打印 True

asyncio.run(main())
