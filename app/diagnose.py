"""Rule-based error diagnosis for the offline demo.

Rules match common compiler/runtime errors and return a likely cause, a short
explanation, concrete fixes and a before/after example. This is a teaching aid,
not a replacement for reading the complete stack trace.
"""

from __future__ import annotations

import re

from .utils import language_label

def _rule(
    rule_id: str,
    language: str,
    pattern: str,
    cause: str,
    confidence: float,
    explanation: str,
    fixes: list[str],
    before: str = "",
    after: str = "",
    checklist: list[str] | None = None,
    error_path: list[dict] | None = None,
    beginner_tip: str = "",
    verification: list[str] | None = None,
) -> dict:
    return {
        "id": rule_id,
        "language": language,
        "pattern": pattern,
        "cause": cause,
        "confidence": confidence,
        "explanation": explanation,
        "fixes": fixes,
        "before": before,
        "after": after,
        "checklist": checklist
        or [
            "对照完整堆栈定位到自己的代码行",
            "只改一处并重新运行以验证假设",
            "为修复后的情况补充一个回归测试",
        ],
        "error_path": error_path or [],
        "beginner_tip": beginner_tip,
        "verification": verification or [],
    }


_RULES: list[dict] = [
    # ---------------- Python ----------------
    _rule(
        "py-indentation",
        "python",
        r"IndentationError|TabError|unexpected indent|expected an indented block|"
        r"inconsistent use of tabs and spaces",
        "缩进不一致或缺少冒号后的缩进",
        0.93,
        "Python 用缩进表示代码块。函数、if、for 等语句的冒号后必须有缩进，同一代码块必须使用一致的空格或 Tab。",
        [
            "检查报错行及上一行，确认冒号后的代码块有缩进。",
            "统一使用 4 个空格，不要混用 Tab 和空格。",
            "检查左括号是否在下一行闭合，括号内换行通常不要求缩进对齐，但代码块要求。",
        ],
        before='if total > 0:\nprint("positive")',
        after='if total > 0:\n    print("positive")',
    ),
    _rule(
        "py-nameerror",
        "python",
        r"NameError: name '([^']+)' is not defined",
        "变量或函数名未定义 / 拼写错误",
        0.9,
        "Python 在当前作用域找不到这个名字。最常见原因是拼写错误、忘记 import、或者变量在另一分支中定义。",
        [
            "核对报错中的名字与定义处是否完全一致（大小写敏感）。",
            "确认定义发生在使用之前，并且处于同一作用域。",
            "如果是函数/类名，检查是否忘记 import。",
        ],
        before="print(total)",
        after="total = 0\nprint(total)",
    ),
    _rule(
        "py-unbound",
        "python",
        r"UnboundLocalError: local variable '([^']+)' referenced before assignment",
        "局部变量在使用前赋值",
        0.9,
        "函数体内只要给变量赋值，Python 就会把它视为局部变量；分支没有走到赋值语句时，读取会报未绑定。",
        [
            "在使用前给变量一个明确的初始值。",
            "如果本意是修改全局变量，使用 global/nonlocal，但优先考虑把它作为参数传入。",
            "检查所有分支，确保每条路径都完成初始化。",
        ],
        before="def f(flag):\n    if flag:\n        result = 1\n    return result",
        after="def f(flag):\n    result = 0\n    if flag:\n        result = 1\n    return result",
    ),
    _rule(
        "py-missing-module",
        "python",
        r"ModuleNotFoundError: No module named '([^']+)'|ImportError: No module named",
        "缺少第三方库或模块名写错",
        0.88,
        "当前 Python 环境没有安装这个模块，或者模块不在 sys.path 中。",
        [
            "确认拼写；标准库不需要安装。",
            "使用 `python -m pip install 包名`，确保安装到当前解释器的环境。",
            "在 IDE 中检查选中的 Python 解释器是否与命令行一致。",
        ],
        before="pip install requests  # 在错误的解释器中运行",
        after="python -m pip install requests\n# 并确认 IDE 使用同一个 Python 解释器",
    ),
    _rule(
        "py-file-not-found",
        "python",
        r"FileNotFoundError: \[Errno 2\]|No such file or directory",
        "文件路径不存在或工作目录不对",
        0.88,
        "程序使用的相对路径是相对于当前工作目录解析的，不一定相对于脚本文件。",
        [
            "打印 os.getcwd() 和绝对路径确认位置。",
            "使用 pathlib.Path(__file__).parent / '文件名' 构造相对于脚本的路径。",
            "检查大小写、扩展名和文件是否真的已创建。",
        ],
        before='open("data.csv")',
        after='from pathlib import Path\npath = Path(__file__).parent / "data.csv"\nwith path.open(encoding="utf-8") as file:\n    ...',
    ),
    _rule(
        "py-index",
        "python",
        r"IndexError: (?:list|string|tuple) index out of range|IndexError: index",
        "下标越界",
        0.9,
        "访问了超出容器长度的下标；空列表、循环边界写错、忘记 -1 都可能导致。",
        [
            "在访问前检查 `0 <= index < len(items)`。",
            "检查循环条件使用的是 `< len()` 还是 `<= len()`。",
            "空列表要单独处理，不能直接访问 items[0]。",
        ],
        before='nums = []\nfirst = nums[0]',
        after='if nums:\n    first = nums[0]\nelse:\n    first = None',
    ),
    _rule(
        "py-key",
        "python",
        r"KeyError: ",
        "字典中不存在该键",
        0.86,
        "用 `dict[key]` 读取了一个不存在的键。",
        [
            "使用 `dict.get(key, default)` 处理可能缺失的键。",
            "如果键必须存在，先判断 `if key in mapping:`，并给出明确的错误信息。",
            "检查键的类型和拼写，特别是从 JSON/CSV 读入的字符串键。",
        ],
        before='value = config["timeout"]',
        after='value = config.get("timeout", 30)',
    ),
    _rule(
        "py-zero-division",
        "python",
        r"ZeroDivisionError: division by zero",
        "除数为零",
        0.94,
        "除法或取模运算的右操作数为 0。",
        [
            "在运算前判断除数是否为 0，并决定返回默认值还是抛出清晰异常。",
            "检查输入是否为空、是否经过过滤。",
            "如果除数是用户输入，必须做范围校验。",
        ],
        before="average = total / count",
        after='if count == 0:\n    raise ValueError("count must be positive")\naverage = total / count',
    ),
    _rule(
        "py-value",
        "python",
        r"ValueError: invalid literal for int\(\)|ValueError: could not convert string to float",
        "字符串无法转换为数字",
        0.9,
        "输入包含空值、字母、全角字符或多余空格，`int()`/`float()` 解析失败。",
        [
            "先 strip() 并验证输入格式，再转换。",
            "捕获 ValueError 并给用户可读的提示。",
            "区分空字符串和数字 0，不要用空字符串的默认值掩盖问题。",
        ],
        before='age = int(input("Age: "))',
        after='raw = input("Age: ").strip()\nif not raw.isdigit():\n    raise ValueError("age must be a non-negative integer")\nage = int(raw)',
    ),
    _rule(
        "py-attribute",
        "python",
        r"AttributeError: '([^']+)' object has no attribute '([^']+)'|AttributeError: .* has no attribute",
        "对象没有该属性 / 方法，或值为 None",
        0.88,
        "对象的类型与预期不同，或者属性名拼写错误；如果对象是 None，说明前一步查找失败。",
        [
            "打印 type(obj) 和 dir(obj) 检查实际类型与可用方法。",
            "确认上一步是否可能返回 None，并在调用前处理。",
            "核对方法名，注意列表是 append 而不是 push。",
        ],
        before="result = user.name",
        after="if user is not None:\n    result = user.name\nelse:\n    result = None",
    ),
    _rule(
        "py-recursion",
        "python",
        r"RecursionError: maximum recursion depth exceeded",
        "递归没有终止条件，或递归深度过大",
        0.92,
        "每次递归调用都必须向终止条件靠近；循环调用（例如 a 调用 b、b 又调用 a）也会触发。",
        [
            "确认递归函数有能到达的 base case。",
            "检查递归参数是否每次变化；例如忘记写 n - 1。",
            "树/图的遍历要记录已访问节点，避免环导致无限递归。",
        ],
        before="def countdown(n):\n    print(n)\n    return countdown(n - 1)",
        after="def countdown(n):\n    if n <= 0:\n        return\n    print(n)\n    countdown(n - 1)",
    ),
    _rule(
        "py-type",
        "python",
        r"TypeError: unsupported operand type\(s\)|TypeError: can only concatenate|"
        r"TypeError: .*NoneType.*not",
        "参与运算的值类型不匹配，或值为 None",
        0.87,
        "例如把字符串和整数相加、把 None 当数字使用。Python 不会自动做很多隐式转换。",
        [
            "打印参与运算的值的 type() 和 repr()。",
            "把输入显式转换为目标类型，并处理转换失败。",
            "如果某个值可能为空，检查上一步为什么返回 None。",
        ],
        before='total = "10" + 5',
        after='total = int("10") + 5',
    ),
    _rule(
        "py-missing-arg",
        "python",
        r"TypeError: .* missing \d+ required positional argument",
        "函数调用缺少必需参数",
        0.92,
        "调用时的参数个数少于函数定义要求。",
        [
            "查看函数签名，补齐参数或提供默认值。",
            "如果不知道参数含义，先阅读 docstring 或类型注解。",
            "不要用位置参数掩盖参数顺序错误，复杂调用建议使用关键字参数。",
        ],
        before="def add(a, b):\n    return a + b\n\nprint(add(1))",
        after="print(add(1, 2))",
    ),
    _rule(
        "py-syntax",
        "python",
        r"SyntaxError: |invalid syntax|unmatched '|' was never closed|"
        r"expected ':'|unterminated string",
        "语法结构不完整或符号不匹配",
        0.82,
        "常见原因包括中文标点、缺少冒号/括号/引号、把赋值写进条件判断等。注意要看报错行的上一行。",
        [
            "检查报错行和上一行的括号、引号、冒号是否成对。",
            "把中文逗号、分号、引号替换为英文半角符号。",
            "先修复最靠前的语法错误，后面的错误可能是连锁反应。",
        ],
        before="if x = 1:\n    print(x)",
        after="if x == 1:\n    print(x)",
    ),
    # ---------------- JavaScript ----------------
    _rule(
        "js-reference",
        "javascript",
        r"ReferenceError: (\w+) is not defined|"
        r"ReferenceError: Cannot access '([^']+)' before initialization",
        "变量未声明或在初始化前使用",
        0.9,
        "JavaScript 找不到这个名字；也可能是 let/const 的暂时性死区导致在声明前访问。",
        [
            "确认变量用 const/let 声明，并且声明发生在使用之前。",
            "检查大小写和拼写，以及作用域是否覆盖当前代码。",
            "如果是模块函数，检查 import/require 是否正确。",
        ],
        before="console.log(total);\nconst total = 10;",
        after="const total = 10;\nconsole.log(total);",
    ),
    _rule(
        "js-undefined-property",
        "javascript",
        r"TypeError: Cannot read propert(?:y|ies) of (?:undefined|null)|"
        r"TypeError: Cannot read properties of undefined|"
        r"Cannot destructure property .* of '(?:undefined|null)'",
        "对象是 undefined 或 null",
        0.93,
        "在访问属性或解构之前，对象没有成功得到值。常见于异步数据还没返回、拼错键名、数组越界。",
        [
            "在访问前打印对象，确认它是预期的结构。",
            "使用可选链（user?.name）作为保护，但不要用它掩盖真正的数据错误。",
            "检查 fetch/await 是否处理了错误，以及 API 返回的字段名是否一致。",
        ],
        before="const name = user.name;",
        after="const name = user?.name ?? \"未知用户\";",
    ),
    _rule(
        "js-not-function",
        "javascript",
        r"TypeError: .* is not a function",
        "调用了一个不是函数的变量",
        0.88,
        "变量可能是 undefined、普通对象，或者被同名变量覆盖；也可能方法名拼错。",
        [
            "打印 typeof 和对象自身，确认方法确实存在。",
            "检查导入的是默认导出还是命名导出，例如 fn 与 { fn }。",
            "检查是否有变量遮蔽了函数名。",
        ],
        before="const result = user.getName;",
        after="const result = user.getName();",
    ),
    _rule(
        "js-syntax",
        "javascript",
        r"SyntaxError: Unexpected token|SyntaxError: Unexpected end of JSON input|"
        r"SyntaxError: .*JSON",
        "语法错误或 JSON 解析失败",
        0.82,
        "代码字符串有未闭合结构，或 JSON.parse 收到了空内容、HTML 错误页、非法 JSON。",
        [
            "查看报错位置前后的括号、逗号、引号。",
            "如果错误来自 JSON.parse，先打印原始响应文本，确认不是 HTML 或空字符串。",
            "使用 try/catch 包裹 JSON.parse，并记录原始内容以便排查。",
        ],
        before="const data = JSON.parse(responseText);",
        after="let data;\ntry {\n  data = JSON.parse(responseText);\n} catch (error) {\n  throw new Error(`Invalid JSON response: ${responseText.slice(0, 80)}`);\n}",
    ),
    _rule(
        "js-recursion",
        "javascript",
        r"RangeError: Maximum call stack size exceeded",
        "递归过深或出现无限递归",
        0.9,
        "递归没有终止条件，或者递归调用没有改变参数；异步场景中也可能出现 Promise 循环。",
        [
            "确认终止条件能在有限步内到达。",
            "检查递归调用的参数是否每一步都向终止条件靠近。",
            "树/图遍历记录已访问节点，必要时改用显式栈。",
        ],
        before="function sum(n) {\n  return sum(n - 1);\n}",
        after="function sum(n) {\n  if (n <= 0) return 0;\n  return n + sum(n - 1);\n}",
    ),
    _rule(
        "js-module",
        "javascript",
        r"Cannot find module '([^']+)'|ERR_MODULE_NOT_FOUND",
        "模块未安装或 require 路径错误",
        0.88,
        "Node 在当前目录找不到这个模块；相对路径缺少 ./ 也是常见原因。",
        [
            "检查 require 的路径是否以 ./ 或 ../ 开头，并确认文件扩展名和大小写。",
            "第三方包使用 npm install 安装，并在项目根目录运行。",
            "确认 import 与 require 没有混用到错误的模块格式（ESM/CommonJS）。",
        ],
        before="const utils = require(\"utils\");",
        after="const utils = require(\"./utils\");",
    ),
    _rule(
        "js-unhandled",
        "javascript",
        r"UnhandledPromiseRejection|Unhandled promise rejection|"
        r"PromiseRejectionHandledWarning",
        "异步 Promise 的拒绝没有被处理",
        0.86,
        "await 调用没有放在 try/catch 中，或者 Promise 链缺少 .catch()。",
        [
            "使用 try/catch 包裹 await。",
            "在 Promise 链末尾添加 .catch(error => ...)。",
            "检查是否忘记 await，导致错误流到事件循环之外。",
        ],
        before="async function load() {\n  const data = await fetch(url);\n}",
        after="async function load() {\n  try {\n    const data = await fetch(url);\n  } catch (error) {\n    console.error(\"load failed\", error);\n  }\n}",
    ),
    # ---------------- Java ----------------
    _rule(
        "java-npe",
        "java",
        r"NullPointerException",
        "对 null 对象调用了方法、字段或自动拆箱",
        0.92,
        "Java 的可空对象没有初始化，或某一步查找返回 null。自动拆箱（Integer 转 int）也可能触发。",
        [
            "找到堆栈中最靠近业务代码的一行，判断哪个对象可能为 null。",
            "对可空参数做显式检查，或使用 Optional 表达“可能没有”。",
            "检查集合查找/Map.get 是否可能返回 null，避免直接用于算术。",
        ],
        before="int length = name.length();",
        after='if (name == null) {\n    throw new IllegalArgumentException("name must not be null");\n}\nint length = name.length();',
    ),
    _rule(
        "java-index",
        "java",
        r"ArrayIndexOutOfBoundsException|IndexOutOfBoundsException",
        "数组或集合下标越界",
        0.91,
        "下标必须满足 0 <= index < length/size。循环条件写成 <= 是常见原因。",
        [
            "检查循环边界，例如 i < array.length。",
            "在访问前判断下标范围。",
            "空数组/空集合需要单独处理，不能访问第 0 个元素。",
        ],
        before="for (int i = 0; i <= nums.length; i++) {\n    sum += nums[i];\n}",
        after="for (int i = 0; i < nums.length; i++) {\n    sum += nums[i];\n}",
    ),
    _rule(
        "java-class-not-found",
        "java",
        r"ClassNotFoundException|NoClassDefFoundError",
        "类路径缺少依赖或类名写错",
        0.86,
        "运行时 JVM 在 classpath 中找不到这个类。Maven/Gradle 依赖未下载、包名和目录不一致、IDE 运行配置错误都可能导致。",
        [
            "确认依赖已添加到 pom.xml/build.gradle 并重新加载。",
            "检查包名、类名和文件名大小写是否一致。",
            "确认 IDE 的运行配置使用了正确的模块和 classpath。",
        ],
        before="java -cp out Main",
        after="java -cp out:lib/mysql-connector-java.jar:. Main",
    ),
    _rule(
        "java-number",
        "java",
        r"NumberFormatException",
        "字符串无法解析为数字",
        0.9,
        "Integer.parseInt/Long.parseLong 收到了空字符串、字母或带空格的文本。",
        [
            "先 trim() 并判断是否为空，再解析。",
            "捕获 NumberFormatException，返回业务错误而不是让程序崩溃。",
            "检查从文件/JSON 读来的字段是否真的是数字。",
        ],
        before="int count = Integer.parseInt(input);",
        after='try {\n    int count = Integer.parseInt(input.trim());\n} catch (NumberFormatException exception) {\n    throw new IllegalArgumentException("count must be an integer", exception);\n}',
    ),
    _rule(
        "java-concurrent-modification",
        "java",
        r"ConcurrentModificationException",
        "遍历集合时直接修改了它",
        0.9,
        "在 for-each 或迭代器遍历中没有通过 Iterator.remove 修改集合，导致迭代器失效。",
        [
            "循环中只读；需要删除时使用 iterator.remove()。",
            "或先收集要删除的元素，循环结束后再 removeAll。",
            "多线程场景使用并发集合或显式同步。",
        ],
        before="for (String item : items) {\n    if (item.isEmpty()) items.remove(item);\n}",
        after="Iterator<String> iterator = items.iterator();\nwhile (iterator.hasNext()) {\n    if (iterator.next().isEmpty()) iterator.remove();\n}",
    ),
    _rule(
        "java-compile-symbol",
        "java",
        r"cannot find symbol|package .* does not exist",
        "编译器找不到类、方法或变量",
        0.88,
        "拼写错误、缺少 import、依赖范围错误或使用了不同 JDK 版本的 API 都可能导致。",
        [
            "核对大小写和拼写，Java 对大小写敏感。",
            "检查 import 是否缺失，以及依赖是否已经下载。",
            "确认项目使用的 JDK 版本包含这个 API。",
        ],
        before="ArrayList<String> list = new ArrayList<>();  // 忘记 import",
        after="import java.util.ArrayList;\n\nArrayList<String> list = new ArrayList<>();",
    ),
    # ---------------- C++ ----------------
    _rule(
        "cpp-file-scope-statement",
        "cpp",
        r"存在正文时不允许未命名的原型参数|parameter list without types is only allowed in a function definition|C/C\+\+\(141\)|unidentified prototype parameter",
        "可执行语句写在了函数外面",
        0.94,
        "C/C++ 的文件作用域只能放声明和定义。像 printf(add(x,y)); 这样的调用必须放进 main 或其他函数体内；编译器在顶层遇到调用语法时，可能把它当成函数声明，于是报参数/原型错误。",
        [
            "把 printf(add(x, y)); 移进 int main(void) { ... }，不要留在文件顶层。",
            "在文件最开始加入 #include <stdio.h>，并写成 printf(\"%d\\n\", add(x, y));。",
            "main 结束前 return 0;；删除函数定义后多余的分号（可选但建议）。",
            "保存后重新编译，确认原来的 C/C++(141) 不存在，并且程序能够运行。",
        ],
        before='int add(int a, int b) {\n    return a + b;\n}\n\nprintf(add(1, 2));',
        after='#include <stdio.h>\n\nint add(int a, int b) {\n    return a + b;\n}\n\nint main(void) {\n    printf("%d\\n", add(1, 2));\n    return 0;\n}',
        checklist=[
            "文件作用域里是否还有别的函数调用或语句？",
            "是否包含了 stdio.h（如果使用 printf）？",
            "printf 的格式串和参数个数是否匹配？",
            "main 是否有返回类型 int 并 return 0？",
        ],
        error_path=[
            {
                "title": "编译器在文件顶层看到函数调用",
                "detail": "C/C++ 的文件作用域只能放声明和定义；printf(...) 是执行语句，不能直接出现在函数外。",
                "evidence": "顶层 printf 调用；C/C++(141)",
            },
            {
                "title": "于是它把代码当成函数原型",
                "detail": "编译器尝试把 printf(...) 当成声明，参数列表里的 add(x,y) 没有类型，后面又出现了类似正文的结构，因此报“未命名的原型参数”。",
                "evidence": "错误码 C/C++(141)；报错聚焦在 printf(add(x,y));",
            },
            {
                "title": "程序还缺少 main 入口",
                "detail": "可执行语句需要放在 main 或其他函数里；没有 main 也无法形成可运行程序。",
                "evidence": "代码中没有 int main(...)",
            },
        ],
        beginner_tip="C 语言不是脚本语言：文件顶层只能写声明和定义，不能直接写 printf 这类执行语句。",
        verification=[
            "在文件顶部加入 #include <stdio.h>，把所有执行语句移进 int main(void)。",
            "重新编译，确认 Problems 中 C/C++(141) 消失。",
            "运行程序，确认输出是两数之和，例如 3。",
        ],
    ),
    _rule(
        "cpp-segfault",
        "cpp",
        r"Segmentation fault|SIGSEGV|core dumped",
        "访问了非法内存地址",
        0.88,
        "常见原因：空指针解引用、数组越界、释放后继续使用、递归过深、未初始化指针。",
        [
            "用 -g -fsanitize=address,undefined 重新编译，获得更准确的定位。",
            "检查指针是否为空，数组下标是否越界。",
            "优先使用 std::vector、std::string 和智能指针，减少手工内存管理。",
        ],
        before="int* value = nullptr;\n*value = 42;",
        after='if (value == nullptr) {\n    throw std::runtime_error("value is null");\n}\n*value = 42;',
    ),
    _rule(
        "cpp-undefined-reference",
        "cpp",
        r"undefined reference to|ld returned 1 exit status",
        "链接阶段找不到实现",
        0.88,
        "声明了函数但没有定义，源文件没有一起编译，或者依赖库没有链接。",
        [
            "确认函数实现了，并且所有 .cpp 文件都参与编译。",
            "确认函数签名（参数类型和 const）与声明完全一致。",
            "第三方库需要同时加 -I 头文件路径和 -L/-l 链接参数。",
        ],
        before="g++ main.cpp -o app",
        after="g++ main.cpp helper.cpp -o app  # 在 main.cpp 中调用 helper.cpp 的实现",
    ),
    _rule(
        "cpp-no-matching",
        "cpp",
        r"no matching function for call to|no matching constructor",
        "函数重载与实参类型不匹配",
        0.85,
        "参数个数或类型无法匹配任何重载；例如 const 引用、隐式转换、命名空间不一致。",
        [
            "查看编译器给出的候选函数列表，对比参数类型和 const 修饰。",
            "确认实参没有发生意外的类型推导（如 int 与 double / size_t）。",
            "必要时显式 static_cast，或在接口设计上使用更明确的类型。",
        ],
        before='void log(std::string& text);\nlog("hello");',
        after='void log(const std::string& text);\nlog("hello");',
    ),
    _rule(
        "cpp-out-of-range",
        "cpp",
        r"std::out_of_range|vector::_M_range_check|basic_string::at",
        "容器下标越界",
        0.92,
        "`.at()` 会检查边界并抛出 std::out_of_range；下标越界通常来自循环条件、空容器或 size 减一。",
        [
            "检查下标是否从 0 开始且小于 size()。",
            "空容器不能访问 front()/back() 或索引 0。",
            "注意 size() 是无符号类型，倒序循环不要写成 i >= 0。",
        ],
        before="for (size_t i = items.size() - 1; i >= 0; --i) { }",
        after="for (size_t i = items.size(); i-- > 0; ) { }",
    ),
    _rule(
        "cpp-badalloc",
        "cpp",
        r"std::bad_alloc|bad_alloc",
        "内存分配失败",
        0.86,
        "容器过大、无限增长、数据全部读入内存或内存泄漏都可能耗尽内存。",
        [
            "检查循环是否无限地向容器追加元素。",
            "分块处理大文件/大数据，避免一次性加载。",
            "检查是否有未释放的资源或递归过深。",
        ],
        before="while (true) {\n    values.push_back(readValue());\n}",
        after="while (std::cin >> value) {\n    values.push_back(value);\n    if (values.size() > MAX_ITEMS) break;\n}",
    ),
    _rule(
        "cpp-double-free",
        "cpp",
        r"free\(\): invalid pointer|double free or corruption|munmap_chunk\(\): invalid pointer",
        "释放了无效或重复释放的指针",
        0.88,
        "同一块内存被 delete 两次、释放了栈地址、或容器析构时又释放了一次。",
        [
            "确认每个 new 只对应一次 delete，或改用智能指针。",
            "不要返回/保存指向局部变量的指针。",
            "容器和手动内存管理不要混用；优先用 std::vector / std::string。",
        ],
        before="int* p = new int(1);\ndelete p;\ndelete p;",
        after="auto p = std::make_unique<int>(1);",
    ),
    # ---------------- Cross-language ----------------
    _rule(
        "any-permission",
        "any",
        r"Permission denied|EACCES|Access is denied",
        "权限不足或目标被占用",
        0.78,
        "当前用户没有读写目标路径的权限，或者文件正在被其他程序占用。",
        [
            "检查路径和文件权限，确认不是系统目录。",
            "关闭可能占用该文件的程序/服务。",
            "在 IDE 或终端中使用一致的运行用户。",
        ],
    ),
]


def _focus_line(error: str, code: str) -> tuple[int | None, str | None]:
    patterns = [
        r"line\s+(\d+)",
        r"第\s*(\d+)\s*行",
        r"\.java:(\d+)\)",
        r"\.cpp:(\d+)",
        r"\.py:(\d+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, error, re.I)
        if not match:
            continue
        line = int(match.group(1))
        if line <= 0:
            continue
        source_line = None
        if code:
            lines = code.splitlines()
            if line <= len(lines):
                source_line = lines[line - 1].strip()[:200]
        return line, source_line
    return None, None


def diagnose_offline(error: str, code: str, language: str) -> dict:
    text = error or ""
    normalized_language = language.lower()

    candidates = [rule for rule in _RULES if rule["language"] in {normalized_language, "any"}]
    matched: list[tuple[dict, re.Match]] = []
    for rule in candidates:
        match = re.search(rule["pattern"], text, re.I | re.M)
        if match:
            matched.append((rule, match))

    # Exact language rules are listed before generic rules; keep the first.
    if matched:
        rule, _ = matched[0]
        focus_line, focus_code = _focus_line(text, code)
        fixes = list(rule["fixes"])
        if focus_line:
            fixes.insert(
                0,
                f"先定位到堆栈指向的第 {focus_line} 行，只检查这一行及它调用的函数。",
            )
        error_path = rule.get("error_path") or [
            {
                "title": "编译器或运行时报告了错误",
                "detail": rule["explanation"],
                "evidence": f"错误文本命中规则 {rule['id']}" + (f"；优先检查第 {focus_line} 行" if focus_line else ""),
            },
            {
                "title": "最可能的代码原因",
                "detail": rule["cause"],
                "evidence": "对照报错行和它的调用链",
            },
        ]
        beginner_tip = rule.get("beginner_tip") or "先只改一处，再重新编译或运行；用新的错误信息验证你的假设。"
        verification = rule.get("verification") or [
            "重新运行触发错误的命令，确认原来的错误消失。",
            "补充一个最小回归用例，确保修复没有引入新问题。",
        ]
        return {
            "summary": f"最可能的原因：{rule['cause']}。",
            "likely_causes": [
                {
                    "cause": rule["cause"],
                    "confidence": rule["confidence"],
                    "explanation": rule["explanation"],
                }
            ],
            "error_path": error_path,
            "fixes": fixes,
            "example": (
                {"before": rule["before"], "after": rule["after"]}
                if rule["before"] and rule["after"]
                else None
            ),
            "beginner_tip": beginner_tip,
            "verification": list(verification),
            "checklist": list(rule["checklist"]),
            "focus_line": focus_line,
            "focus_code": focus_code,
            "language": normalized_language,
            "rule_id": rule["id"],
            "language_label": language_label(normalized_language)
            if normalized_language in {"python", "java", "javascript", "cpp"}
            else normalized_language,
        }

    focus_line, focus_code = _focus_line(text, code)
    fixes = [
        "提供完整报错、完整堆栈、最小可复现代码和输入；缺少这些信息时任何诊断都只能猜测。",
        "从堆栈中第一处属于你项目的位置开始，而不是从最顶层的库代码开始。",
        "检查最近改动，并用二分法（注释一半代码）缩小范围。",
    ]
    if focus_line:
        fixes.insert(1, f"优先检查第 {focus_line} 行附近以及它使用的变量。")
    return {
        "summary": "错误信息不足，暂时无法确定具体根因。",
        "likely_causes": [
            {
                "cause": "缺少上下文",
                "confidence": 0.32,
                "explanation": "当前文本没有命中常见错误模式，需要完整堆栈、输入和复现步骤才能进一步判断。",
            }
        ],
        "error_path": [
            {
                "title": "错误信息不足",
                "detail": "当前文本没有命中常见错误模式，无法把代码状态和报错一步对应起来。",
                "evidence": "需要完整堆栈、最小可复现代码和输入",
            }
        ],
        "fixes": fixes,
        "example": None,
        "beginner_tip": "先把完整错误文本和最小复现代码准备好；只截最后一行通常会丢掉根因。",
        "verification": [
            "补全信息后重新提交诊断",
            "按修复步骤修改后重新运行，确认原错误消失",
        ],
        "checklist": [
            "复制完整堆栈（不要只截最后一行）",
            "提供最小可复现代码和输入",
            "说明环境、依赖版本和最近改动",
        ],
        "focus_line": focus_line,
        "focus_code": focus_code,
        "language": normalized_language,
        "rule_id": "generic",
        "language_label": language_label(normalized_language)
        if normalized_language in {"python", "java", "javascript", "cpp"}
        else normalized_language,
    }
