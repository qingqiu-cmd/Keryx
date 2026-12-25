"""Java package/path and local class checks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from .workspace_common import workspace_issue


_PACKAGE_RE = re.compile(r"^\s*package\s+([A-Za-z_][\w.]*)\s*;", re.M)
_PUBLIC_TYPE_RE = re.compile(
    r"\bpublic\s+(?:final\s+|abstract\s+|sealed\s+|non-sealed\s+|strictfp\s+)*"
    r"(?:class|interface|enum|record)\s+([A-Za-z_]\w*)"
)
_IMPORT_RE = re.compile(r"^\s*import\s+(static\s+)?([A-Za-z_][\w.]*(?:\.\*)?)\s*;", re.M)


@dataclass
class _JavaFile:
    path: str
    package: str
    public_type: str
    imports: list[tuple[int, bool, str]]


def _parse_java(path: str, content: str) -> _JavaFile:
    package_match = _PACKAGE_RE.search(content)
    package = package_match.group(1) if package_match else ""
    public_match = _PUBLIC_TYPE_RE.search(content)
    public_type = public_match.group(1) if public_match else ""
    imports: list[tuple[int, bool, str]] = []
    for match in _IMPORT_RE.finditer(content):
        imports.append(
            (
                content.count("\n", 0, match.start()) + 1,
                bool(match.group(1)),
                match.group(2),
            )
        )
    return _JavaFile(path=path, package=package, public_type=public_type, imports=imports)


def analyze_java(files: list[dict]) -> tuple[list[dict], dict]:
    java_files = [
        item
        for item in files
        if item.get("language") == "java" and item["role"] == "source"
    ]
    parsed = [_parse_java(item["path"], item.get("content", "")) for item in java_files]
    issues: list[dict] = []
    classes: dict[str, list[_JavaFile]] = {}

    for info in parsed:
        stem = PurePosixPath(info.path).stem
        if info.public_type and info.public_type != stem:
            issues.append(
                workspace_issue(
                    file=info.path,
                    line=0,
                    severity="high",
                    category="structure",
                    rule_id="java.public-class-name",
                    title=f"public 类 {info.public_type} 与文件名 {stem} 不一致",
                    message="Java 要求 public 顶层类型名与文件名一致，否则编译器会报错。",
                    suggestion=f"把文件重命名为 {info.public_type}.java，或修改 public 类型名。",
                )
            )

        if info.package:
            expected = info.package.replace(".", "/") + "/" + PurePosixPath(info.path).name
            if not info.path.endswith(expected):
                issues.append(
                    workspace_issue(
                        file=info.path,
                        line=0,
                        severity="medium",
                        category="structure",
                        rule_id="java.package-path",
                        title="包声明与目录结构不一致",
                        message=(
                            f"package {info.package} 期望源码路径以 {expected} 结尾，"
                            f"当前路径是 {info.path}。"
                        ),
                        suggestion="移动文件到与包名匹配的目录，或修正 package 声明。",
                    )
                )

        fqn = f"{info.package}.{stem}" if info.package else stem
        classes.setdefault(fqn, []).append(info)

    for fqn, group in classes.items():
        if len(group) < 2:
            continue
        files_in_group = [item.path for item in group]
        issues.append(
            workspace_issue(
                file=group[0].path,
                line=0,
                severity="high",
                category="structure",
                rule_id="java.duplicate-class",
                title=f"同一包中存在重复类 {fqn}",
                message="多个源码文件声明了同一个全限定类名，编译时会冲突。",
                suggestion="删除或重命名重复的类/文件，确保同一 FQN 只有一个定义。",
                related_files=files_in_group,
            )
        )

    local_packages = {item.package for item in parsed if item.package}
    local_prefixes = set(local_packages)
    for package in local_packages:
        parts = package.split(".")
        for index in range(2, len(parts) + 1):
            local_prefixes.add(".".join(parts[:index]))

    for info in parsed:
        for line, is_static, imported in info.imports:
            if is_static or imported.endswith(".*"):
                continue
            if imported in classes:
                continue
            if not any(
                imported == prefix or imported.startswith(prefix + ".")
                for prefix in local_prefixes
            ):
                continue
            issues.append(
                workspace_issue(
                    file=info.path,
                    line=line,
                    severity="high",
                    category="imports",
                    rule_id="java.missing-local-import",
                    title=f"本地 import {imported} 找不到对应类",
                    message=(
                        "该 import 位于项目自己的包前缀下，但载入的 Java 文件中没有"
                        "对应的全限定类。可能漏了文件、包名写错，或类被删除。"
                    ),
                    suggestion="检查 import、包声明、文件名，并确认相关类文件已一起载入。",
                    related_files=[info.path],
                )
            )

    metrics = {
        "java_files": len(java_files),
        "java_classes": len(classes),
        "java_local_import_checks": sum(
            len(info.imports)
            for info in parsed
            if info.imports
        ),
    }
    return issues, metrics
