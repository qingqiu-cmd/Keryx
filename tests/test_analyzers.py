from app.analyzers.review import review_code


def test_python_ast_finds_eval_and_bare_except():
    code = "def f(x):\n    try:\n        return eval(x)\n    except:\n        pass\n"
    result = review_code(code, "python")
    titles = {item["title"] for item in result["issues"]}
    assert "使用了 eval" in titles
    assert "使用了裸 except" in titles
    assert result["score"] < 100


def test_python_ast_finds_mutable_default_and_loop_mutation():
    code = (
        "def f(items=[]):\n"
        "    for item in items:\n"
        "        items.append(item)\n"
        "    return items\n"
    )
    result = review_code(code, "python")
    titles = {item["title"] for item in result["issues"]}
    assert "可变对象被用作默认参数" in titles
    assert "遍历列表时修改列表" in titles


def test_python_syntax_error_is_reported_not_raised():
    result = review_code("def broken(:\n    pass\n", "python")
    assert result["issues"]
    assert result["issues"][0]["severity"] == "critical"
    assert result["issues"][0]["category"] == "syntax"


def test_javascript_pattern_rules():
    code = (
        "var x = 1;\n"
        "if (x == '1') { console.log('select ' + user); }\n"
        "try { run(); } catch (e) {}\n"
        "const token = 'sk-1234567890abcdef';\n"
    )
    result = review_code(code, "javascript")
    titles = {item["title"] for item in result["issues"]}
    assert "使用了 var" in titles
    assert "使用了非严格相等" in titles
    assert "疑似硬编码凭据" in titles


def test_cpp_unsafe_string_functions_are_flagged():
    code = "int main(){ char b[10]; strcpy(b, user); return 0; }\n"
    result = review_code(code, "cpp")
    assert any("不安全的 C 字符串函数" in item["title"] for item in result["issues"])


def test_clean_python_has_no_issues():
    code = 'def add(a: int, b: int) -> int:\n    """返回两数之和。"""\n    return a + b\n'
    result = review_code(code, "python")
    assert result["issues"] == []
    assert result["score"] == 100


def test_python_is_with_string_literal_is_flagged():
    code = 'def is_admin(role):\n    return role is "admin"\n'
    result = review_code(code, "python")
    titles = {item["title"] for item in result["issues"]}
    assert "用 is 比较字面量" in titles


def test_javascript_fetch_without_await_is_flagged():
    code = (
        "async function loadMembers() {\n"
        "  const response = fetch('/api/members');\n"
        "  const data = await response.json();\n"
        "  return data;\n"
        "}\n"
    )
    result = review_code(code, "javascript")
    titles = {item["title"] for item in result["issues"]}
    assert "fetch 返回值没有 await" in titles


def test_java_string_equality_and_command_exec_are_flagged():
    code = (
        "class A {\n"
        '  void f(String name) { if (name == "admin") { Runtime.getRuntime().exec(cmd); } }\n'
        "}\n"
    )
    result = review_code(code, "java")
    titles = {item["title"] for item in result["issues"]}
    assert "用 == 比较 String" in titles
    assert "Runtime.exec 执行命令" in titles


def test_cpp_scanf_printf_and_bits_header_are_flagged():
    code = (
        "#include <bits/stdc++.h>\n"
        'int main() { char b[10]; scanf("%s", b); printf(user); }\n'
    )
    result = review_code(code, "cpp")
    titles = {item["title"] for item in result["issues"]}
    assert "scanf 使用了无宽度 %s" in titles
    assert "printf 使用了非字面量格式串" in titles
    assert "使用了非标准的 bits/stdc++.h" in titles
