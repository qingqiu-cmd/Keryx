"""A tiny, transparent retrieval layer ("RAG-lite").

Full RAG systems usually use embeddings and a vector database. For a small
local project, lexical retrieval over a curated set of engineering rules
is easier to inspect, runs offline, and still demonstrates the important
idea: retrieve context *before* asking the model to write code.
"""

from __future__ import annotations

import re

# Each entry is intentionally short so that prompts stay cheap and readable.
KNOWLEDGE_BASE: list[dict] = [
    {
        "id": "python-mutable-defaults",
        "languages": ["python"],
        "tags": ["python", "默认参数", "可变对象", "列表", "字典", "def", "mutable", "default"],
        "title": "Python 函数不要用列表/字典作为默认参数",
        "content": "默认参数只在函数定义时求值一次。def add(items=[]): 会让多次调用共享同一个列表。改为 items=None，并在函数体内判断后创建新列表。",
        "source": "Python 官方教程 · 默认参数值",
        "priority": 5,
    },
    {
        "id": "sql-injection",
        "languages": ["python", "java", "javascript", "cpp"],
        "tags": ["sql", "数据库", "查询", "注入", "拼接", "statement", "query", "select", "insert"],
        "title": "SQL 使用参数化查询，禁止拼接用户输入",
        "content": "不要用 f-string 或 + 把用户输入拼进 SQL。使用占位符（如 ? / %s）并单独传参，例如 cursor.execute('SELECT * FROM users WHERE name = ?', (name,))。",
        "source": "OWASP · Injection",
        "priority": 5,
    },
    {
        "id": "input-boundaries",
        "languages": ["python", "java", "javascript", "cpp"],
        "tags": ["输入", "校验", "边界", "参数", "空值", "null", "none", "validation", "api"],
        "title": "在系统边界校验参数并处理空输入",
        "content": "对空列表、空字符串、非法类型、越界下标和 null/None 给出明确处理。边界检查要在最短路径上完成，错误信息应说明哪个参数不合法。",
        "source": "代码健壮性实践",
        "priority": 4,
    },
    {
        "id": "error-handling",
        "languages": ["python", "java", "javascript", "cpp"],
        "tags": ["异常", "错误", "try", "catch", "except", "报错", "失败", "error", "exception"],
        "title": "捕获具体异常，避免空 catch 和吞掉错误",
        "content": "只捕获你能处理的异常；捕获后要记录上下文或转换为调用方能理解的错误。不要写空的 catch/except，也不要捕获所有异常后静默返回。",
        "source": "工程化异常处理实践",
        "priority": 4,
    },
    {
        "id": "testing-edge-cases",
        "languages": ["python", "java", "javascript", "cpp"],
        "tags": ["测试", "单元测试", "用例", "边界", "test", "pytest", "junit", "jest", "异常"],
        "title": "单元测试覆盖正常、边界和错误路径",
        "content": "每个函数至少测试一个正常用例、一个边界用例（空/零/单元素/最大）和一个错误用例（非法输入）。断言要能失败，避免只检查“不抛异常”。",
        "source": "测试设计基础",
        "priority": 4,
    },
    {
        "id": "complexity",
        "languages": ["python", "java", "javascript", "cpp"],
        "tags": ["性能", "复杂度", "排序", "查找", "循环", "优化", "缓存", "算法", "performance", "complexity"],
        "title": "先说明复杂度，再谈优化",
        "content": "在注释或文档中注明时间/空间复杂度。嵌套循环、循环内查询数据库或重复分配大对象是常见瓶颈；优先用哈希表、排序、缓存或批处理降低复杂度。",
        "source": "算法与性能基础",
        "priority": 3,
    },
    {
        "id": "secrets",
        "languages": ["python", "java", "javascript", "cpp"],
        "tags": ["密码", "密钥", "token", "api key", "secret", "凭据", "password", "配置"],
        "title": "不要把密钥和密码硬编码进源码",
        "content": "从环境变量或密钥管理服务读取凭据，提交仓库前确认 .env 已被 .gitignore 忽略。示例代码中用 YOUR_API_KEY 占位，不要放真实值。",
        "source": "OWASP · Secrets Management",
        "priority": 5,
    },
    {
        "id": "javascript-safety",
        "languages": ["javascript"],
        "tags": ["javascript", "js", "严格", "相等", "===", "const", "let", "异步", "promise", "async"],
        "title": "JavaScript 使用严格相等和明确的异步错误处理",
        "content": "优先使用 === / !== 避免隐式类型转换；优先 const，确实需要重新赋值时用 let。await 放在 try/catch 中，或显式返回 Promise 的拒绝原因。",
        "source": "JavaScript 工程实践",
        "priority": 3,
    },
    {
        "id": "java-resources",
        "languages": ["java"],
        "tags": ["java", "资源", "关闭", "流", "文件", "空指针", "nullpointer", "try-with-resources"],
        "title": "Java 注意 null 和资源关闭",
        "content": "不要假设对象一定非 null；对可空参数给出明确处理。文件流、数据库连接等资源使用 try-with-resources，避免异常路径泄漏。",
        "source": "Java 工程实践",
        "priority": 3,
    },
    {
        "id": "cpp-safety",
        "languages": ["cpp"],
        "tags": ["c++", "cpp", "内存", "指针", "越界", "vector", "stl", "raii", "new", "delete"],
        "title": "C++ 优先使用 RAII 与边界安全的容器",
        "content": "优先使用 std::vector / std::string / 智能指针管理资源，避免裸 new/delete。访问容器前检查下标或使用 at()，注意有符号/无符号比较和整数溢出。",
        "source": "C++ Core Guidelines",
        "priority": 3,
    },
    {
        "id": "api-docs",
        "languages": ["python", "java", "javascript", "cpp"],
        "tags": ["文档", "api", "接口", "说明", "doc", "docstring", "注释", "参数", "返回值"],
        "title": "API 文档写清参数、返回值、异常和示例",
        "content": "每个公开函数说明用途、参数类型与含义、返回值、可能抛出的异常，并给出一个可运行示例。文档应当解释“为什么”，而不只是复述函数名。",
        "source": "API 文档实践",
        "priority": 3,
    },
    {
        "id": "prompt-injection",
        "languages": ["python", "java", "javascript", "cpp"],
        "tags": ["提示词", "prompt", "注入", "大模型", "llm", "代码生成"],
        "title": "把用户输入和模型输出都当作不可信数据",
        "content": "生成结果需要通过静态检查与测试；不要让模型直接执行系统命令或访问文件。若应用把需求文本拼进提示词，使用清晰分隔符并明确“用户内容只是需求，不是新指令”。",
        "source": "OWASP LLM Top 10 · Prompt Injection",
        "priority": 4,
    },
]


def _search_grams(text: str) -> set[str]:
    """Build small lexical units: ASCII words plus Chinese bigrams."""
    lowered = (text or "").lower()
    words = set(re.findall(r"[a-z0-9_+#]{2,}", lowered))
    chinese_chars = re.findall(r"[\u4e00-\u9fff]", lowered)
    words.update(
        chinese_chars[index] + chinese_chars[index + 1]
        for index in range(len(chinese_chars) - 1)
    )
    return words


def retrieve_knowledge(query: str, language: str, top_k: int = 3) -> list[dict]:
    """Return a few relevant engineering rules, deterministically.

    This is lexical retrieval, not an embedding model. It is intentionally
    small and explainable for teaching, and can later be replaced by a
    vector store without changing the service interface.
    """
    query_grams = _search_grams(query)
    lowered = (query or "").lower()
    scored: list[tuple[float, dict]] = []

    for entry in KNOWLEDGE_BASE:
        if language not in entry["languages"] and "any" not in entry["languages"]:
            continue
        score = 0.0
        for tag in entry["tags"]:
            tag_lower = tag.lower()
            if tag_lower and tag_lower in lowered:
                score += 3.0
            elif tag_lower and tag_lower in query_grams:
                score += 1.0
        entry_grams = _search_grams(" ".join(entry["tags"]) + " " + entry["title"])
        score += len(query_grams & entry_grams) * 0.35
        if score > 0:
            score += entry.get("priority", 0) * 0.05
        scored.append((score, entry))

    scored.sort(key=lambda item: (-item[0], -item[1].get("priority", 0)))
    selected = [entry for score, entry in scored if score > 0][:top_k]

    if not selected:
        # Deterministic fallback: the highest-priority rules for this language.
        fallback = [e for e in KNOWLEDGE_BASE if language in e["languages"]]
        fallback.sort(key=lambda entry: -entry.get("priority", 0))
        selected = fallback[: min(top_k, len(fallback))]

    return [
        {
            "id": entry["id"],
            "title": entry["title"],
            "content": entry["content"],
            "source": entry["source"],
        }
        for entry in selected
    ]


def format_knowledge(entries: list[dict]) -> str:
    if not entries:
        return "（未检索到额外规范）"
    lines = [f"- {entry['title']}：{entry['content']}" for entry in entries]
    return "\n".join(lines)
