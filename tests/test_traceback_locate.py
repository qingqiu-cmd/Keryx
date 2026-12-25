import textwrap

from app.traceback_locate import locate_error


def _make_project(tmp_path):
    root = tmp_path / "study_demo"
    package = root / "study_demo"
    tests = root / "tests"
    package.mkdir(parents=True)
    tests.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "models.py").write_text("class Task:\n    pass\n", encoding="utf-8")
    (package / "reporting.py").write_text(
        textwrap.dedent(
            """\
            def overdue(tasks):
                return [task for task in tasks if today > task.due_date]
            """
        ),
        encoding="utf-8",
    )
    (tests / "test_demo.py").write_text(
        textwrap.dedent(
            """\
            from study_demo.models import Task
            from study_demo.reporting import overdue


            def test_overdue():
                task = Task()
                assert overdue([task]) == []
            """
        ),
        encoding="utf-8",
    )
    return root, tests / "test_demo.py", package / "reporting.py"


def test_locate_error_reads_context_and_test_imports(tmp_path):
    root, test_file, reporting = _make_project(tmp_path)
    error = (
        "ERROR: test_overdue\n"
        "Traceback (most recent call last):\n"
        f'  File "{test_file}", line 7, in test_overdue\n'
        f'  File "{reporting}", line 2, in overdue\n'
        "TypeError: '>' not supported between instances of 'date' and 'str'\n"
    )
    data = locate_error(error, str(root))
    paths = {item["path"] for item in data["files"]}
    assert str(reporting) in paths
    assert str(test_file) in paths
    assert str(root / "study_demo" / "models.py") in paths
    reporting_entry = next(item for item in data["files"] if item["path"] == str(reporting))
    assert reporting_entry["lines"] == [2]
    assert reporting_entry["functions"] == ["overdue"]
    assert "def overdue" in reporting_entry["code"]
    assert "test_overdue" in data["combined_code"]
    assert data["message"].startswith("根据报错定位到")


def test_locate_error_marks_assertion_test_file(tmp_path):
    root, test_file, _ = _make_project(tmp_path)
    error = (
        "FAIL: test_overdue\n"
        "Traceback (most recent call last):\n"
        f'  File "{test_file}", line 7, in test_overdue\n'
        "AssertionError: assert [] == [Task()]\n"
    )
    data = locate_error(error, str(root))
    test_entry = next(item for item in data["files"] if item["path"] == str(test_file))
    assert test_entry["is_test"] is True
    assert test_entry["lines"] == [7]
    assert any(item["path"].endswith("models.py") for item in data["files"])


def test_locate_error_outside_root_is_not_read(tmp_path):
    root, _, _ = _make_project(tmp_path)
    outside = tmp_path / "outside.py"
    outside.write_text("print('secret')\n", encoding="utf-8")
    error = f'File "{outside}", line 1, in <module>\nNameError: name "x" is not defined\n'
    data = locate_error(error, str(root))
    assert data["files"]
    assert data["files"][0]["readable"] is False
    assert data["files"][0]["code"] == ""
    assert "secret" not in data["combined_code"]
