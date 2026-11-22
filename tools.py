from datetime import datetime

def get_current_time() ->str:
    """返回当前日期时间"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def calculate(expression: str) -> str:
    """计算数学表达式，比如 ‘23 * 45 + 1’ """
    allowed = set("0123456789+-*/(). %")     # 定义了允许出现的字符集：数字、加减乘除、括号、小数点、空格、百分号
    if not set(expression) <= allowed:        # 判断传进来的表达式里的所有字符，是不是都在 allowed 集合里面
        raise ValueError("表达式包含不允许的字符")      # 如果包含 a、b、_、[ 等任何不在白名单里的字符，直接抛出 ValueError 拒绝执行
    return eval(expression, {"__builtins__": {}}, {})    # 在求值时，这个表达式只能用最基础的数学运算，不能用任何 Python 提供的工具函数

# 把函数的“说明书”写给大模型看（JSON Schema 格式）
tools = [
    {
        "type" : "function",
        "function" : {
            "name" : "get_current_time",
            "description" : "获取当前的日期和时间",
            "parameters" : {
                "type" : "object",
                "properties" : {}     # 因为获取当前时间没有参数，所以"required"也不需要
            }
        }
    },
    {
        "type" : "function",
        "function" : {
            "name" : "calculate",                  # 工具(函数)名
            "description" : "计算一个数学表达式",      # 这个工具是干嘛的（大模型主要靠这句话来决定要不要用它！！）
            "parameters" : {                       # 参数，可能多个
                "type" : "object",                 # 告诉大模型，你要传给我的这组参数是一个“对象”
                "properties" : {                  # 定义传参字段的规则，可能有多个传参，每个参数字段一个单独字典定义规则
                    "expression" : {               # "expression"表达式参数字段规则
                        "type" : "string",                        # 告诉大模型，这个字段的数据类型必须是字符串（不能传数字 23*45，得传带引号的 "23*45"）
                        "description" : "要计算的表达式，如 23*45"   # 这是最关键的！ 告诉大模型这个字段是干嘛用的。如果大模型想算 10+20，看到这个描述，它就知道要在 expression 里填 "10+20"
                    }
                },
                "required" : ["expression"]     # 传参（必填），因为可能需要多个传参所以是列表
            }
        }
    },
]

# 函数名 -> 实际函数 的映射
tools_map = {"get_current_time" : get_current_time, "calculate" : calculate}


"""
    执行工具，任何异常都转成 (False, 错误说明)，绝不向上抛
"""
def safe_run(name, args):
    if not isinstance(args, dict):                               # 不是python对象无法 **args 传参给工具函数
        return False, f"参数必须是对象，收到的是{type(args).__name__}"
    if name not in tools_map:                                     # 模型幻觉出一个工具名，工具名不存在
        return False, f"工具{name}不存在，可用工具:{','.join(tools_map.keys())}"
    try:
        out = tools_map[name](**args)
    except TypeError as e:                           # 参数与工具签名不匹配
        return False, f"参数与工具签名不匹配：{e}"        # 获取到底哪出错的具体原因
    except Exception as e:                           # 捕获除了参数类型错误之外的所有其他异常
        return False, f"{type(e).__name__}：{e}"     # 获取异常的类型名和具体错误信息
    if out is None:                                 # 成功了，但是这个函数没有返回值
        return True, "工具执行完成，无返回值"
    return True, str(out)

