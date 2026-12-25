from __future__ import annotations

from app.cli import main


def test_cli_generate_outputs_code(capsys):
    exit_code = main(["generate", "用 Python 实现二分查找"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "def binary_search" in captured.out


def test_cli_generate_writes_output_file(tmp_path, capsys):
    target = tmp_path / "solution.py"
    exit_code = main(
        ["generate", "用 Python 实现二分查找", "-o", str(target)]
    )
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "def binary_search" in target.read_text(encoding="utf-8")
    assert "已写入" in captured.err


def test_cli_review_fail_on_high(tmp_path, capsys):
    source = tmp_path / "danger.py"
    source.write_text("def run(value):\n    return eval(value)\n", encoding="utf-8")

    exit_code = main(["review", str(source), "--fail-on", "high"])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "使用了 eval" in captured.out
    assert "达到 high 阈值" in captured.err


def test_cli_status(capsys):
    exit_code = main(["status"])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Keryx" in captured.out
    assert "provider" in captured.out
