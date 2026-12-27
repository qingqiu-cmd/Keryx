"""Chinese rendering for common Ruff and Mypy diagnostics."""

from app.workspace_i18n import localize_workspace_data


def _issue(source: str, title: str) -> dict:
    return {
        "source": source,
        "title": title,
        "message": title.split(": ", 1)[-1],
        "suggestion": "",
    }


def test_common_ruff_and_mypy_diagnostics_are_localized() -> None:
    data = {
        "issues": [
            _issue("ruff", "ruff B006: Do not use mutable data structures for parameter defaults"),
            _issue("ruff", "ruff SIM115: Use a context manager for opening files"),
            _issue("ruff", "ruff RUF012: Mutable default value for class attribute"),
            _issue("ruff", "ruff F841: Local variable `unused` is assigned to but never used"),
            _issue("mypy", 'mypy: Library stubs not installed for "yaml"  [import-untyped]'),
            _issue("mypy", 'mypy: "Task" has no attribute "priority"'),
            _issue(
                "mypy",
                "mypy: Incompatible types in assignment "
                '(expression has type "str", variable has type "date")',
            ),
        ]
    }
    localized = localize_workspace_data(data, "zh")
    issues = localized["issues"]

    assert "不要用可变数据结构作为参数默认值" in issues[0]["title"]
    assert "使用上下文管理器打开文件" in issues[1]["title"]
    assert "类属性使用了可变默认值" in issues[2]["title"]
    assert "局部变量 `unused` 赋值后未使用" in issues[3]["title"]
    assert '库 "yaml" 缺少类型存根' in issues[4]["title"]
    assert 'Task 没有属性 "priority"' in issues[5]["title"]
    assert '赋值类型不兼容（表达式类型为 "str"，变量类型为 "date"）' in issues[6]["title"]
