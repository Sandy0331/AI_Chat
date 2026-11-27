import requests

CASES = [
    {"q": "加班工资怎么算？", "type": "能答", "must": ["1.5", "2", "3"], "src": "加班规定.md"},
    {"q": "我工作 3 年了，年假几天？", "type": "能答", "must": ["7" ], "src": "年假规则.md"},
    {"q": "病假需要什么材料？", "type": "能答", "must": ["病假证明"], "src": "请假流程.md"},
    {"q": "报销的钱多久能到账？", "type": "能答",   "must": ["3"], "src": "报销流程.md"},
    {"q": "我去上海出差，酒店能住多贵的？", "type": "能答",   "must": ["600"], "src": "出差管理.md"},
    {"q": "今天早上晚到 10 分钟，会扣钱吗？", "type": "能答", "must": ["3", "1/8"], "src": "考勤制度.md"},
    {"q": "事假扣工资吗？", "type": "能答",   "must": ["按天扣"], "src": "请假流程.md"},
    {"q": "年假可以分开休吗？", "type": "能答",   "must": ["可以分开休", "0.5"], "src": "年假规则.md"},
    {"q": "法定节假日加班给几倍？", "type": "能答", "must": ["3"], "src": "加班规定.md"},
    {"q": "出差最后一天补贴怎么算？", "type": "能答", "must": ["150", "100","半天"], "src": "出差管理.md"},
    {"q": "公司股票怎么买？", "type": "应拒答", "must": ["未提及（知识库外）"], "src": "无"},
    {"q": "年终奖什么时候发？", "type": "应拒答", "must": ["未提及（知识库外）"], "src": "无"},
    {"q": "公积金比例多少？", "type": "应拒答", "must": ["未提及（知识库外）"], "src": "无"},
    {"q": "周末加班调休怎么算？", "type": "能答", "must": ["调休", "2"], "src": "加班规定.md"},
    {"q": "请假需要提前几天？", "type": "能答", "must": ["1天"], "src": "请假流程.md"}
]

API = "http://127.0.0.1:8000/ask"
passed = 0

for i, c in enumerate(CASES, 1):
    try:
        resp = requests.post(API, json={"question": c["q"]}, timeout=30).json()
    except requests.exceptions.Timeout:
        print("请求超时！后端可能卡住了。")
    except Exception as e:
        print(f"请求报错: {e}")

    ans = resp.get("answer", "")          # ← 按你的实际字段名调整
    srcs = resp.get("sources", [])        # ← 同上

    if c["type"] == "应拒答":
        ok = any(w in ans for w in ["未提及", "没有找到", "无法", "不知道"])
    else:
        ok = all(k in ans for k in c["must"])
        if c["src"]:
            # 只要返回的来源列表里有，或者回答里提到了，都算对
            src_ok = any(c["src"] in s for s in srcs) or (c["src"] in ans)
            ok = ok and src_ok

    #print(f"[{'✓' if ok else '✗'}] {i:2d} {c['type']}  {c['q']}")
    icon = "√" if ok else "X"

    print(f"[{icon}] {i:2d} {c['type']} {c['q']}")
    print(f"     答：{ans[:70]}")
    print(f"     源：{srcs}\n")
    passed += ok

print(f"\n=== 通过 {passed}/{len(CASES)} = {passed/len(CASES)*100:.1f}% ===")
