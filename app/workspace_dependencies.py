"""Dependency-manifest checks for multi-file workspaces.

The workspace checker is intentionally local and deterministic: it never
downloads packages or resolves the full dependency graph. It only compares
what the loaded manifests actually say, so duplicates and conflicting pins
are reported without pretending to be a package manager.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .analyzers.common import make_issue

try:  # Python 3.11+
    import tomllib  # type: ignore
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 fallback
    tomllib = None  # type: ignore


REQUIREMENT_RE = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]+\])?\s*(?P<spec>.*)$"
)
GRADLE_DEP_RE = re.compile(
    r"(?:implementation|api|compileOnly|runtimeOnly|testImplementation|"
    r"testCompileOnly|testRuntimeOnly)\s*[\(\s]\s*['\"](?P<group>[^:'\"]+):"
    r"(?P<artifact>[^:'\"]+):(?P<version>[^'\"]+)['\"]"
)


def package_name(value: str) -> str:
    """Normalise a dependency name for duplicate detection."""
    return re.sub(r"[-_.]+", "-", (value or "").strip().lower())


def _spec(value: str) -> str:
    return re.sub(r"\s+", "", (value or "").strip())


def _line_of(content: str, needle: str, after: int = 0) -> int:
    for index, line in enumerate(content.splitlines(), start=1):
        if index > after and needle in line:
            return index
    return 0


def _issue(
    *,
    file: str,
    line: int,
    severity: str,
    category: str,
    rule_id: str,
    title: str,
    message: str,
    suggestion: str,
    related_files: list[str] | None = None,
) -> dict:
    data = make_issue(
        severity=severity,
        line=line,
        category=category,
        title=title,
        message=message,
        suggestion=suggestion,
        source="static",
    )
    data.update(
        {
            "file": file,
            "column": 0,
            "scope": "project",
            "rule_id": rule_id,
            "related_files": related_files or [],
        }
    )
    return data


def _requirements_entries(
    path: str, content: str
) -> list[dict]:
    entries: list[dict] = []
    for number, raw in enumerate(content.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith(("-", "git+", "http://", "https://", "file:")):
            continue
        match = REQUIREMENT_RE.match(line)
        if not match:
            continue
        name = match.group("name")
        spec = match.group("spec").split(";", 1)[0].strip()
        entries.append(
            {
                "name": package_name(name),
                "raw_name": name,
                "spec": _spec(spec),
                "display_spec": spec,
                "line": number,
                "file": path,
                "section": "requirements",
            }
        )
    return entries


def _pep508_entries(values, *, path: str, content: str, section: str) -> list[dict]:
    entries: list[dict] = []
    for value in values or []:
        if not isinstance(value, str):
            continue
        line = value.split(";", 1)[0].strip()
        match = REQUIREMENT_RE.match(line)
        if not match:
            continue
        name = match.group("name")
        spec = match.group("spec").split(";", 1)[0].strip()
        entries.append(
            {
                "name": package_name(name),
                "raw_name": name,
                "spec": _spec(spec),
                "display_spec": spec,
                "line": _line_of(content, name),
                "file": path,
                "section": section,
            }
        )
    return entries


def _pyproject_entries(path: str, content: str) -> list[dict]:
    entries: list[dict] = []
    project = None
    if tomllib is not None:
        try:
            project = tomllib.loads(content)
        except Exception:
            project = None
    if isinstance(project, dict):
        project_table = project.get("project") if isinstance(project.get("project"), dict) else {}
        entries.extend(
            _pep508_entries(
                project_table.get("dependencies"),
                path=path,
                content=content,
                section="project.dependencies",
            )
        )
        optional = project_table.get("optional-dependencies")
        if isinstance(optional, dict):
            for group, values in optional.items():
                entries.extend(
                    _pep508_entries(
                        values,
                        path=path,
                        content=content,
                        section=f"optional:{group}",
                    )
                )
        poetry = project.get("tool", {}).get("poetry", {}) if isinstance(project.get("tool"), dict) else {}
        if isinstance(poetry, dict):
            for group in ("dependencies", "dev-dependencies"):
                table = poetry.get(group)
                if isinstance(table, dict):
                    for name, value in table.items():
                        if name.lower() == "python":
                            continue
                        spec = value if isinstance(value, str) else ""
                        entries.append(
                            {
                                "name": package_name(name),
                                "raw_name": name,
                                "spec": _spec(spec),
                                "display_spec": spec,
                                "line": _line_of(content, name),
                                "file": path,
                                "section": f"poetry.{group}",
                            }
                        )
        return entries

    # Fallback for Python 3.10 without tomllib: read the dependency arrays
    # with a conservative line scanner. This intentionally ignores complex
    # TOML syntax rather than guessing.
    in_dependencies = False
    for number, raw in enumerate(content.splitlines(), start=1):
        stripped = raw.strip()
        if re.match(r"^dependencies\s*=\s*\[", stripped):
            in_dependencies = True
            continue
        if in_dependencies:
            if "]" in stripped:
                in_dependencies = False
            match = re.search(r"['\"]([^'\"]+)['\"]", stripped)
            if match:
                name = match.group(1)
                parsed = REQUIREMENT_RE.match(name)
                if parsed:
                    entries.append(
                        {
                            "name": package_name(parsed.group("name")),
                            "raw_name": parsed.group("name"),
                            "spec": _spec(parsed.group("spec").split(";", 1)[0]),
                            "display_spec": parsed.group("spec").split(";", 1)[0],
                            "line": number,
                            "file": path,
                            "section": "project.dependencies",
                        }
                    )
    return entries


def _load_package_json(content: str) -> tuple[dict, list[str]]:
    duplicates: list[str] = []

    def hook(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                duplicates.append(str(key))
            result[key] = value
        return result

    value = json.loads(content, object_pairs_hook=hook)
    return value if isinstance(value, dict) else {}, duplicates


def _package_json_entries(path: str, content: str) -> tuple[list[dict], list[dict]]:
    issues: list[dict] = []
    entries: list[dict] = []
    try:
        data, duplicate_keys = _load_package_json(content)
    except Exception:
        return entries, issues

    for key in dict.fromkeys(duplicate_keys):
        line = _line_of(content, f'"{key}"')
        issues.append(
            _issue(
                file=path,
                line=line,
                severity="medium",
                category="dependencies",
                rule_id="dep.json-duplicate-key",
                title=f"package.json 中重复的键：{key}",
                message="同一个 JSON 对象里出现了重复键，不同工具对保留哪一项的行为不一致。",
                suggestion="删除重复的键，只保留一个明确的值。",
            )
        )

    sections = (
        "dependencies",
        "devDependencies",
        "peerDependencies",
        "optionalDependencies",
    )
    for section in sections:
        table = data.get(section)
        if not isinstance(table, dict):
            continue
        for name, spec in table.items():
            entries.append(
                {
                    "name": package_name(str(name)),
                    "raw_name": str(name),
                    "spec": _spec(str(spec)),
                    "display_spec": str(spec),
                    "line": _line_of(content, f'"{name}"'),
                    "file": path,
                    "section": section,
                }
            )
    return entries, issues


def _pom_entries(path: str, content: str) -> tuple[list[dict], list[dict]]:
    entries: list[dict] = []
    issues: list[dict] = []
    try:
        root = ET.fromstring(content)
    except Exception:
        return entries, issues

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    for section in root.iter():
        if local(section.tag) != "dependencies":
            continue
        for dep in list(section):
            if local(dep.tag) != "dependency":
                continue
            values = {}
            for child in dep:
                values[local(child.tag)] = (child.text or "").strip()
            group = values.get("groupId", "")
            artifact = values.get("artifactId", "")
            version = values.get("version", "")
            if not group or not artifact:
                continue
            entries.append(
                {
                    "name": package_name(f"{group}:{artifact}"),
                    "raw_name": f"{group}:{artifact}",
                    "spec": _spec(version),
                    "display_spec": version,
                    "line": _line_of(content, artifact),
                    "file": path,
                    "section": "maven",
                }
            )
    return entries, issues


def _gradle_entries(path: str, content: str) -> list[dict]:
    entries: list[dict] = []
    for number, line in enumerate(content.splitlines(), start=1):
        match = GRADLE_DEP_RE.search(line)
        if not match:
            continue
        coordinate = f"{match.group('group')}:{match.group('artifact')}"
        entries.append(
            {
                "name": package_name(coordinate),
                "raw_name": coordinate,
                "spec": _spec(match.group("version")),
                "display_spec": match.group("version"),
                "line": number,
                "file": path,
                "section": "gradle",
            }
        )
    return entries


def _duplicate_entries(
    entries: list[dict],
    *,
    scope: str,
    label: str,
    related: list[str] | None = None,
    cross_file_only: bool = False,
    conflicts_only: bool = False,
) -> list[dict]:
    """Compare the same package name within one manifest or one ecosystem."""
    by_name: dict[str, list[dict]] = {}
    for entry in entries:
        by_name.setdefault(entry["name"], []).append(entry)

    issues: list[dict] = []
    for name, group in by_name.items():
        if len(group) < 2:
            continue
        specs = {entry["spec"] for entry in group}
        first = group[0]
        files = sorted({entry["file"] for entry in group})
        if cross_file_only and len(files) < 2:
            continue
        if conflicts_only and len(specs) < 2:
            continue
        if len(specs) > 1:
            issues.append(
                _issue(
                    file=first["file"],
                    line=first["line"],
                    severity="medium",
                    category="dependencies",
                    rule_id="dep.conflicting-version",
                    title=f"{label}中依赖 {first['raw_name']} 的版本不一致",
                    message=(
                        f"同一依赖在不同位置出现了不同版本/约束："
                        + "；".join(
                            f"{entry['file']} 第 {entry['line']} 行 = "
                            f"{entry['display_spec'] or '未固定版本'}"
                            for entry in group
                        )
                        + "。"
                    ),
                    suggestion="确定一个期望版本，删除重复声明或统一版本约束。",
                    related_files=sorted({entry["file"] for entry in group}) if scope == "ecosystem" else files,
                )
            )
        else:
            issues.append(
                _issue(
                    file=first["file"],
                    line=first["line"],
                    severity="low",
                    category="dependencies",
                    rule_id="dep.duplicate",
                    title=f"{label}中重复声明了依赖 {first['raw_name']}",
                    message="相同依赖被声明了多次；包管理器可能只采用其中一项。",
                    suggestion="删除重复项，保留一个声明。",
                    related_files=files,
                )
            )
    return issues


def analyze_dependencies(files: list[dict]) -> tuple[list[dict], dict]:
    """Return cross-file dependency issues and a few transparent metrics."""
    issues: list[dict] = []
    entries: list[dict] = []

    requirements = [item for item in files if item["role"] == "requirements"]
    for item in requirements:
        current = _requirements_entries(item["path"], item["content"])
        entries.extend(current)
        issues.extend(
            _duplicate_entries(
                current,
                scope="manifest",
                label="requirements",
            )
        )

    pyprojects = [item for item in files if item["role"] == "pyproject"]
    for item in pyprojects:
        current = _pyproject_entries(item["path"], item["content"])
        entries.extend(current)
        issues.extend(
            _duplicate_entries(
                current,
                scope="manifest",
                label="pyproject",
            )
        )

    packages = [item for item in files if item["role"] == "package-json"]
    for item in packages:
        current, package_issues = _package_json_entries(item["path"], item["content"])
        entries.extend(current)
        issues.extend(package_issues)
        issues.extend(
            _duplicate_entries(
                current,
                scope="manifest",
                label="package.json",
            )
        )
    if len(packages) > 1:
        package_entries = [
            entry
            for entry in entries
            if entry["file"] in {item["path"] for item in packages}
        ]
        issues.extend(
            _duplicate_entries(
                package_entries,
                scope="ecosystem",
                label="多个 package.json ",
                cross_file_only=True,
                conflicts_only=True,
            )
        )

    poms = [item for item in files if item["role"] == "pom"]
    for item in poms:
        current, pom_issues = _pom_entries(item["path"], item["content"])
        entries.extend(current)
        issues.extend(pom_issues)
        issues.extend(
            _duplicate_entries(
                current,
                scope="manifest",
                label="pom.xml",
            )
        )

    gradles = [item for item in files if item["role"] == "gradle"]
    for item in gradles:
        current = _gradle_entries(item["path"], item["content"])
        entries.extend(current)
        issues.extend(
            _duplicate_entries(
                current,
                scope="manifest",
                label="build.gradle",
            )
        )
    # Requirements and PEP 621 metadata often describe the same project.
    if requirements and pyprojects:
        python_entries = [
            entry
            for entry in entries
            if entry["file"] in {item["path"] for item in requirements}
            or entry["file"] in {item["path"] for item in pyprojects}
        ]
        issues.extend(
            _duplicate_entries(
                python_entries,
                scope="ecosystem",
                label="requirements 与 pyproject ",
                cross_file_only=True,
                conflicts_only=True,
            )
        )

    metrics = {
        "manifest_count": len(requirements)
        + len(pyprojects)
        + len(packages)
        + len(poms)
        + len(gradles),
        "dependency_declarations": len(entries),
        "dependency_issues": len(issues),
    }
    return issues, metrics
