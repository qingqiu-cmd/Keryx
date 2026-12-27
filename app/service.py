"""Application service: orchestration, LLM fallbacks, static review, history."""

from __future__ import annotations

import ast
import copy
import re
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from . import prompts
from .analyzers.common import (
    build_static_summary,
    calculate_score,
    dedupe_issues,
    sort_issues,
)
from .analyzers.review import review_code
from .completion import complete_offline as _complete_offline
from .completion_stats import CompletionStats
from .completion_cache import CompletionCache
from .config import Settings
from .db import HistoryStore
from .diagnose import diagnose_offline as _diagnose_offline
from .docgen import generate_docs_offline as _generate_docs_offline
from .explain import explain_offline as _explain_offline
from .knowledge import format_knowledge, retrieve_knowledge
from .locations import (
    canonical_path,
    merge_location_maps,
    relative_location_path,
    resolve_text_locations,
    symbol_location_map_from_chunks,
    symbol_location_map_from_code,
    unique_locations,
)
from .llm import LLMClient, LLMError
from .offline import detect_task, generate_offline as _generate_offline
from .offline_i18n import localize_offline, translate_offline
from .ui_language import current_ui_language
from .policy import PRODUCT_PERMISSIONS
from .static_tools import run_static_tools, tool_status
from .testgen import generate_tests_offline as _generate_tests_offline
from .vivado.bundle import create_ego1_bundle
from .file_identity import evaluate as evaluate_file_identity
from .fim import FimClient, FimError, clean_completion, looks_like_explanation
from .context.assembler import build_completion_context
from .indexer.symbol_store import WorkspaceIndex
from .symbol_insight import build_symbol_insight, build_symbol_outline
from .vivado.context import build_context, report_signature
from .vivado.diagnose_file import diagnose_file
from .vivado.embedding import EmbeddingRanker
from .vivado.reranker import LinearReranker
from .vivado.report import analyze_vivado_project, list_vivado_projects
from .vivado.source_view import read_source_view
from .workspace_analysis import analyze_workspace, workspace_root_causes
from .traceback_locate import locate_error as locate_error_from_traceback
from .workspace_common import (
    dedupe_workspace_issues,
    sort_workspace_issues,
    workspace_summary,
)
from .workspace_sessions import WorkspaceSessionStore
from .workspace_i18n import localize_workspace_data
from .utils import (
    JsonExtractError,
    detect_language,
    detect_language_from_code,
    extract_json_object,
    language_label,
    redact_secrets,
    snippet_title,
    strip_code_fence,
)

OFFLINE_MODEL = "deterministic-rules-v1"
DEFAULT_FOLLOW_UPS = [
    "为这段代码生成单元测试",
    "从边界条件和复杂度角度审查代码",
    "生成 API 文档",
]
OFFLINE_WARNINGS = {
    "generate": "离线演示模式：结果来自内置模板或骨架，未调用大模型。",
    "complete": "离线演示模式：补全基于缩进和块头启发式，复杂补全需要配置大模型。",
    "review": "离线演示模式：仅运行静态规则，未进行语义审查。",
    "explain": "离线演示模式：解释来自结构解析，不包含模型对业务意图的理解。",
    "ask": "离线演示模式：问答只能复述结构解析结果，不能回答开放式问题。",
    "tests": "离线演示模式：测试来自内置任务用例或测试骨架。",
    "docs": "离线演示模式：文档由结构解析生成，业务语义需要作者补充。",
    "diagnose": "离线演示模式：诊断基于常见错误模式匹配。",
    "workspace": "离线演示模式：项目检查基于 AST、正则和依赖清单规则，未调用大模型。",
}
ALLOWED_SEVERITIES = {"critical", "high", "medium", "low", "info"}


def _as_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _string_list(value, limit: int = 8) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()][:limit]


def _strip_fenced_code(value) -> str:
    text = str(value or "").strip()
    if text.startswith("```"):
        return strip_code_fence(text).strip()
    return text


def _looks_like_python_syntax_error(test_code: str) -> bool:
    try:
        ast.parse(test_code)
    except SyntaxError:
        return True
    return False


def generate_offline(*args, **kwargs):
    return localize_offline(_generate_offline(*args, **kwargs))


def diagnose_offline(*args, **kwargs):
    return localize_offline(_diagnose_offline(*args, **kwargs))


def generate_docs_offline(*args, **kwargs):
    return localize_offline(_generate_docs_offline(*args, **kwargs))


def explain_offline(*args, **kwargs):
    return localize_offline(_explain_offline(*args, **kwargs))


def generate_tests_offline(*args, **kwargs):
    return localize_offline(_generate_tests_offline(*args, **kwargs))


def complete_offline(*args, **kwargs):
    return localize_offline(_complete_offline(*args, **kwargs))


class KeryxService:
    def __init__(self, settings: Settings, store: HistoryStore) -> None:
        self.settings = settings
        self.store = store
        self.llm = LLMClient(settings)
        self.workspace_sessions = WorkspaceSessionStore(ttl_seconds=1800, max_items=24)
        self._vivado_context_cache: dict = {}
        self.embedding_ranker = EmbeddingRanker(self.settings)
        self.vivado_reranker = LinearReranker()
        self.fim = FimClient(self.settings)
        self.completion_stats = CompletionStats(store)
        self.completion_cache = CompletionCache(
            settings.database_path if settings.completion_cache_persist else None
        )
        self.workspace_indexes: dict[str, WorkspaceIndex] = {}

    # ------------------------------------------------------------------
    # Infrastructure helpers
    # ------------------------------------------------------------------
    def _add_warning(self, warnings: list[str], message: str) -> None:
        text = redact_secrets(" ".join((message or "").split()))
        if text and text not in warnings:
            warnings.append(text)

    def _workspace_index_for_root(self, root: str):
        target = canonical_path(root)
        if not target:
            return None
        for key, index in self.workspace_indexes.items():
            if canonical_path(key) == target:
                return index
        return None

    def _diagnose_location_map(
        self, root: str, file_path: str, code: str, language: str
    ) -> dict[str, list[dict]]:
        maps: list[dict[str, list[dict]]] = []
        index = self._workspace_index_for_root(root)
        if index is not None:
            maps.append(symbol_location_map_from_chunks(index.chunks(), root))
        maps.append(symbol_location_map_from_code(code, language, root, file_path))
        return merge_location_maps(*maps)

    def _attach_diagnose_locations(
        self,
        data: dict,
        *,
        error: str,
        root: str,
        file_path: str,
        code: str,
        language: str,
    ) -> None:
        locations = self._diagnose_location_map(root, file_path, code, language)
        current_file = relative_location_path(file_path, root) if file_path else ""
        data["file_path"] = current_file

        for cause in data.get("likely_causes", []):
            cause["locations"] = resolve_text_locations(
                f"{cause.get('cause', '')} {cause.get('explanation', '')}",
                locations,
            )
        for step in data.get("error_path", []):
            step["locations"] = resolve_text_locations(
                f"{step.get('title', '')} {step.get('detail', '')} {step.get('evidence', '')}",
                locations,
            )
        fixes = list(data.get("fixes") or [])
        data["fix_locations"] = [
            resolve_text_locations(str(item), locations) for item in fixes
        ]

        collected: list[dict] = []
        for example in data.get("example_files", []):
            file_value = str(example.get("file") or "").strip()
            function = str(example.get("function") or "").strip()
            normalized = relative_location_path(file_value, root) if file_value else ""
            candidates = locations.get(function, []) if function else []
            if normalized and candidates:
                matching = [item for item in candidates if item.get("file") == normalized]
                if matching:
                    candidates = matching
            if not candidates and not function:
                candidates = resolve_text_locations(
                    f"{example.get('before', '')} {example.get('after', '')}",
                    locations,
                    1,
                )
            if candidates:
                chosen = candidates[0]
                example["file"] = chosen.get("file") or normalized
                example["function"] = chosen.get("name") or function
                example["line"] = int(chosen.get("line") or 0)
                collected.append(chosen)
            elif normalized:
                example["file"] = normalized

        collected.extend(resolve_text_locations(str(data.get("summary") or ""), locations, 8))
        for item in data.get("likely_causes", []):
            collected.extend(item.get("locations", []))
        for item in data.get("error_path", []):
            collected.extend(item.get("locations", []))
        for item in data.get("fix_locations", []):
            collected.extend(item)
        unique = unique_locations(collected)
        data["locations"] = unique

        focus_line = data.get("focus_line")
        focus_file = ""
        focus_function = ""
        if focus_line:
            all_locations = [
                item for items in locations.values() for item in items
            ]
            containing = [
                item
                for item in all_locations
                if int(item.get("line") or 0) <= int(focus_line)
                <= int(item.get("end_line") or item.get("line") or 0)
            ]
            files = {str(item.get("file") or "") for item in containing}
            if current_file and current_file in files:
                focus_file = current_file
            elif len(files) == 1:
                focus_file = next(iter(files))
            if focus_file:
                candidates = [item for item in containing if item.get("file") == focus_file]
                if candidates:
                    focus_function = str(
                        max(candidates, key=lambda item: int(item.get("line") or 0)).get(
                            "name", ""
                        )
                    )
        data["focus_file"] = focus_file
        data["focus_function"] = focus_function

    def _initial_fallback(self, warnings: list[str]) -> bool:
        if self.settings.provider_requested == "llm" and not self.settings.any_llm_ready:
            self._add_warning(
                warnings,
                "请求使用大模型，但未配置 KERYX_LLM_API_KEY，已使用离线演示引擎。",
            )
            return True
        return False

    def _llm_json(
        self,
        system: str,
        user: str,
        max_tokens: int | None = None,
        model: str | None = None,
        task: str | None = None,
        validate=None,
        warnings: list[str] | None = None,
    ):
        """Call the model for a task and return ``(payload, result)``.

        When a task has a route, the resolved primary route and up to two
        fallback routes are attempted in order.  Only retryable errors move to
        the next route (timeout, network, 401/403, 429, 5xx, empty content,
        non-JSON, JSON parse failure and schema validation failure).  The
        ``result`` records every attempt so callers can surface the actual
        provider, model and whether a fallback was used.
        """
        if not self.settings.any_llm_ready:
            raise LLMError(
                "未配置 KERYX_LLM_API_KEY（或任务路由 Key）。",
                kind="missing_key",
            )
        base_kwargs = {
            "system": system,
            "user": user,
            "json_mode": True,
            "max_tokens": max_tokens,
        }

        if not task:
            if model and model != self.settings.llm_model:
                base_kwargs["model"] = model
            result = self.llm.chat(**base_kwargs)
            try:
                payload = extract_json_object(result.content)
            except JsonExtractError as exc:
                raise LLMError(
                    "模型输出不是合法的 JSON 对象。", kind="json_parse"
                ) from exc
            if validate is not None:
                payload = validate(payload)
            return payload, result

        chain = self.settings.route_chain(task)
        attempts: list[dict] = []
        last_error: LLMError | None = None
        for index, route in enumerate(chain):
            limit_error = self._llm_limit_error()
            if limit_error is not None:
                limit_error.attempts = attempts
                raise limit_error
            kwargs = dict(base_kwargs)
            kwargs.update(
                {
                    "model": route["model"],
                    "base_url": route["base_url"],
                    "api_key": route["api_key"],
                    "api_style": route["api_style"],
                    "proxy": route["proxy"],
                }
            )
            if route.get("extra_body"):
                kwargs["extra_body"] = route["extra_body"]
            started = time.perf_counter()
            try:
                result = self.llm.chat(**kwargs)
                try:
                    payload = extract_json_object(result.content)
                except JsonExtractError as exc:
                    raise LLMError(
                        "模型输出不是合法的 JSON 对象。", kind="json_parse"
                    ) from exc
                if validate is not None:
                    payload = validate(payload)
            except LLMError as exc:
                attempts.append(self._attempt_record(index, route, exc, started))
                self._record_llm_attempt(task, attempts[-1], warnings)
                last_error = exc
                if not exc.retryable or index >= len(chain) - 1:
                    break
                next_route = chain[index + 1]
                if warnings is not None:
                    detail = " ".join(str(exc).split())[:200]
                    self._add_warning(
                        warnings,
                        f"任务 {task} 的模型 {route.get('provider_id') or 'default'}"
                        f"/{route.get('model') or ''} 调用失败：{detail}；"
                        f"尝试回退到 {next_route.get('provider_id') or 'default'}"
                        f"/{next_route.get('model') or ''}。",
                    )
                continue
            except Exception as exc:  # Programming/transport surprises must not be hidden.
                wrapped = LLMError(
                    f"模型调用出现未预期错误：{exc}", kind="bad_response"
                )
                attempts.append(self._attempt_record(index, route, wrapped, started))
                self._record_llm_attempt(task, attempts[-1], warnings)
                last_error = wrapped
                break
            attempts.append(self._attempt_record(index, route, None, started, result))
            self._record_llm_attempt(task, attempts[-1], warnings)
            result.attempts = list(attempts)
            result.fallback_used = index > 0
            result.provider = str(
                route.get("provider_id") or route.get("provider") or result.provider or ""
            )
            return payload, result

        error = last_error or LLMError("大模型调用失败。", kind="unknown")
        error.attempts = attempts
        raise error

    @staticmethod
    def _attempt_record(
        index: int,
        route: dict,
        error: LLMError | None,
        started: float,
        result=None,
    ) -> dict:
        record = {
            "attempt": index + 1,
            "provider": str(route.get("provider_id") or route.get("provider") or ""),
            "model": str(route.get("model") or ""),
            "ok": error is None,
            "elapsed_ms": max(0, int((time.perf_counter() - started) * 1000)),
        }
        if result is not None:
            record["prompt_tokens"] = int(getattr(result, "prompt_tokens", 0) or 0)
            record["completion_tokens"] = int(
                getattr(result, "completion_tokens", 0) or 0
            )
        if error is not None:
            record["kind"] = str(getattr(error, "kind", "") or "unknown")
            detail = redact_secrets(" ".join(str(error).split()))
            record["error"] = detail[:300]
        return record

    def _llm_price_entry(self, provider: str, model: str) -> dict | None:
        prices = self.settings.llm_price_map
        if not prices:
            return None
        provider_key = (provider or "").lower()
        model_key = (model or "").lower()
        for key in (f"{provider_key}/{model_key}", provider_key, model_key):
            entry = prices.get(key)
            if isinstance(entry, dict):
                return entry
        return None

    def _llm_attempt_cost(
        self,
        provider: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> float:
        entry = self._llm_price_entry(provider, model)
        if not entry:
            return 0.0
        try:
            return round(
                int(prompt_tokens or 0) / 1_000_000 * float(entry.get("input") or 0.0)
                + int(completion_tokens or 0)
                / 1_000_000
                * float(entry.get("output") or 0.0),
                6,
            )
        except (TypeError, ValueError):
            return 0.0

    def _record_llm_attempt(
        self,
        task: str | None,
        attempt: dict,
        warnings: list[str] | None = None,
    ) -> None:
        provider = str(attempt.get("provider") or "")
        model = str(attempt.get("model") or "")
        prompt_tokens = int(attempt.get("prompt_tokens") or 0)
        completion_tokens = int(attempt.get("completion_tokens") or 0)
        cost = self._llm_attempt_cost(provider, model, prompt_tokens, completion_tokens)
        try:
            self.store.record_llm_usage(
                task=task or "",
                provider=provider,
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                elapsed_ms=int(attempt.get("elapsed_ms") or 0),
                ok=bool(attempt.get("ok")),
                kind=str(attempt.get("kind") or ""),
                cost=cost,
            )
        except Exception:
            if warnings is not None:
                self._add_warning(
                    warnings, "LLM 用量统计写入失败，但本次结果仍可用。"
                )

    def _llm_limit_error(self) -> LLMError | None:
        token_limit = int(self.settings.llm_daily_token_limit or 0)
        cost_limit = float(self.settings.llm_daily_cost_limit or 0.0)
        rate_limit = int(self.settings.llm_rate_limit_per_minute or 0)
        if token_limit <= 0 and cost_limit <= 0 and rate_limit <= 0:
            return None
        try:
            if token_limit > 0 or cost_limit > 0:
                today = self.store.llm_usage_today()
                if token_limit > 0 and int(today.get("total_tokens") or 0) >= token_limit:
                    return LLMError(
                        f"已达到本地每日 token 预算上限（{token_limit}）；"
                        "请提高 KERYX_LLM_DAILY_TOKEN_LIMIT 或等待次日。",
                        kind="local_budget",
                    )
                if cost_limit > 0 and float(today.get("cost") or 0.0) >= cost_limit:
                    return LLMError(
                        f"已达到本地每日费用预算上限（{cost_limit}）；"
                        "请提高 KERYX_LLM_DAILY_COST_LIMIT 或等待次日。",
                        kind="local_budget",
                    )
            if rate_limit > 0:
                recent = self.store.llm_usage_recent_count(60)
                if recent >= rate_limit:
                    return LLMError(
                        f"本地 LLM 调用频率超过限制（每分钟 {rate_limit} 次）；请稍后重试。",
                        kind="local_rate_limit",
                    )
        except Exception:
            return None
        return None

    def _fallback_warning(self, warnings: list[str], exc: Exception) -> None:
        detail = " ".join(str(exc).split())
        if len(detail) > 260:
            detail = detail[:259] + "…"
        self._add_warning(
            warnings,
            f"大模型调用失败，已切换到离线演示引擎：{detail}",
        )

    def _resolve_language(
        self, language: str, text: str, code: str | None = None
    ) -> str:
        if language != "auto":
            return language
        detected = detect_language(text or "")
        if not detected and code:
            detected = detect_language_from_code(code)
        return detected or "python"

    def _detect_error_language(self, error: str) -> str:
        text = error or ""
        if "java.lang" in text or "NullPointerException" in text or "Exception in thread" in text:
            return "java"
        if "ReferenceError" in text or "Cannot read propert" in text or re.search(r"\.js:\d+", text):
            return "javascript"
        if "Segmentation fault" in text or "std::" in text or "#include" in text or "SIGSEGV" in text:
            return "cpp"
        if any(token in text for token in ("xvlog", "xelab", "VRFC", "Verilog", "SystemVerilog", "endmodule", "always @")):
            return "verilog"
        if "Traceback" in text or "NameError" in text or "IndentationError" in text or "ModuleNotFoundError" in text:
            return "python"
        return detect_language(text) or "python"

    def _meta(
        self,
        provider: str,
        model: str,
        started: float,
        warnings: list[str],
        fallback: bool,
        *,
        attempts: list[dict] | None = None,
        fallback_used: bool = False,
        provider_id: str = "",
    ) -> dict:
        return {
            "provider": provider,
            "model": model,
            "elapsed_ms": max(0, int((time.perf_counter() - started) * 1000)),
            "warnings": list(dict.fromkeys(warnings)),
            "fallback": fallback,
            "requested_provider": self.settings.provider_requested,
            "attempts": list(attempts or []),
            "fallback_used": bool(fallback_used),
            "provider_id": provider_id,
        }

    def _finish(
        self,
        *,
        action: str,
        language: str,
        title: str,
        data: dict,
        provider: str,
        model: str,
        started: float,
        warnings: list[str],
        fallback: bool,
        attempts: list[dict] | None = None,
        fallback_used: bool = False,
        provider_id: str = "",
    ) -> tuple[dict, dict]:
        meta = self._meta(
            provider,
            model,
            started,
            warnings,
            fallback,
            attempts=attempts,
            fallback_used=fallback_used,
            provider_id=provider_id,
        )
        safe_title = redact_secrets(" ".join((title or "未命名任务").split()))
        status = str(data.get("status") or "ok")
        if status not in {"ok", "warn", "error"}:
            status = "ok"
        try:
            self.store.add(
                action=action,
                language=language,
                title=safe_title[:160],
                provider=provider,
                status=status,
                elapsed_ms=meta["elapsed_ms"],
            )
        except Exception:
            meta["warnings"].append("历史记录写入失败，但本次结果仍可用。")
        return data, meta

    def _offline_warnings(self, feature: str, warnings: list[str]) -> None:
        self._add_warning(warnings, OFFLINE_WARNINGS[feature])

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------
    def _normalize_generation_payload(
        self, payload: dict, prompt: str
    ) -> dict:
        if "code" not in payload:
            raise LLMError("模型响应缺少 code 字段。")
        code_value = payload.get("code")
        if code_value is None:
            raise LLMError("模型响应中的 code 为空值。")
        code = _strip_fenced_code(code_value)
        title = str(payload.get("title") or "").strip() or snippet_title(prompt)
        explanation = str(payload.get("explanation") or "").strip()
        if not explanation:
            explanation = "模型没有提供解释。请结合代码和需求自行核对关键假设。"
        follow_ups = _string_list(payload.get("follow_ups"), 3)
        for fallback in DEFAULT_FOLLOW_UPS:
            if len(follow_ups) >= 3:
                break
            if fallback not in follow_ups:
                follow_ups.append(fallback)
        return {
            "title": title,
            "code": code,
            "explanation": explanation,
            "follow_ups": follow_ups[:3],
        }

    @staticmethod
    def _needs_repair(issues: list[dict]) -> bool:
        return any(item.get("severity") in {"critical", "high"} for item in issues)

    def _generation_steps(
        self,
        *,
        language: str,
        retrieval: list[dict],
        title: str,
        code: str,
        issues: list[dict],
        provider: str,
        model: str,
        repair_attempted: bool,
        repair_succeeded: bool,
        fallback: bool,
        offline_steps: list[dict] | None = None,
    ) -> list[dict]:
        if offline_steps:
            steps = list(offline_steps)
        else:
            steps = [
                {
                    "title": "解析需求",
                    "detail": f"目标语言 {language_label(language)}；生成结果标题：{title}。",
                }
            ]
        steps.insert(
            1,
            {
                "title": "检索规范",
                "detail": (
                    f"命中 {len(retrieval)} 条规范："
                    + "、".join(item["title"] for item in retrieval[:3])
                    if retrieval
                    else "未命中额外规范。"
                ),
            },
        )
        if provider == "llm":
            if not offline_steps:
                steps.append(
                    {
                        "title": "生成初稿",
                        "detail": f"使用 {model} 生成 {len(code.splitlines())} 行代码。",
                    }
                )
        issue_summary = build_static_summary(issues)
        steps.append(
            {
                "title": "静态验证",
                "detail": issue_summary,
            }
        )
        if repair_attempted:
            steps.append(
                {
                    "title": "自动修复",
                    "detail": (
                        "根据高严重度静态问题发起一次修复，修复后重新检查。"
                        if repair_succeeded
                        else "自动修复调用失败，保留初稿并给出警告。"
                    ),
                }
            )
        if fallback:
            steps.append(
                {
                    "title": "回退",
                    "detail": "大模型不可用，已使用离线模板/骨架完成本次结果。",
                }
            )
        steps.append(
            {
                "title": "完成",
                "detail": (
                    "高严重度问题已处理，请继续用单元测试和人工审查验证语义。"
                    if not self._needs_repair(issues)
                    else "仍存在高严重度问题，请重点复核警告与静态问题列表。"
                ),
            }
        )
        return steps

    def generate(
        self, prompt: str, language: str, context: str = ""
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        language = self._resolve_language(language, prompt)
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        retrieval = retrieve_knowledge(f"{prompt}\n{context[:600]}", language)
        knowledge = format_knowledge(retrieval)
        provider = "offline"
        model = OFFLINE_MODEL
        data: dict | None = None
        repair_attempted = False
        repair_succeeded = False

        if self.settings.active_provider == "llm":
            try:
                system, user = prompts.build_generation_messages(
                    prompt, language, context, knowledge
                )
                payload, result = self._llm_json(
                    system, user, task="generate", warnings=warnings
                )
                data = self._normalize_generation_payload(payload, prompt)
                provider = "llm"
                model = result.model
                issues = review_code(data["code"], language)["issues"]

                if data["code"] and self._needs_repair(issues):
                    repair_attempted = True
                    try:
                        repair_system, repair_user = prompts.build_repair_messages(
                            prompt, language, context, data["code"], issues, knowledge
                        )
                        repair_payload, repair_result = self._llm_json(
                            repair_system, repair_user, task="repair", warnings=warnings
                        )
                        repaired = self._normalize_generation_payload(
                            repair_payload, prompt
                        )
                        if repaired["code"]:
                            data = repaired
                            model = repair_result.model
                            repair_succeeded = True
                        else:
                            self._add_warning(
                                warnings, "自动修复没有返回代码，保留初稿。"
                            )
                    except LLMError as exc:
                        self._add_warning(
                            warnings,
                            f"自动修复调用失败，保留初稿：{exc}",
                        )

                issues = review_code(data["code"], language)["issues"]
                if self._needs_repair(issues):
                    self._add_warning(
                        warnings,
                        "生成结果仍存在高/严重度静态问题，请结合问题列表人工复核。",
                    )
                if not data["code"]:
                    self._add_warning(
                        warnings,
                        "模型没有返回代码，可能是拒绝请求或无法完成；请阅读 explanation。",
                    )
                data.update(
                    {
                        "language": language,
                        "language_label": language_label(language),
                        "task": detect_task(prompt) or "llm",
                        "from_template": False,
                        "retrieval": retrieval,
                    }
                )
                data["steps"] = self._generation_steps(
                    language=language,
                    retrieval=retrieval,
                    title=data["title"],
                    code=data["code"],
                    issues=issues,
                    provider="llm",
                    model=model,
                    repair_attempted=repair_attempted,
                    repair_succeeded=repair_succeeded,
                    fallback=fallback,
                )
            except LLMError as exc:
                self._fallback_warning(warnings, exc)
                fallback = True
                data = None

        if data is None:
            data = generate_offline(prompt, language, fallback=fallback)
            provider = "offline"
            model = OFFLINE_MODEL
            self._offline_warnings("generate", warnings)
            data["retrieval"] = retrieval
            issues = review_code(data["code"], language)["issues"]
            data["steps"] = self._generation_steps(
                language=language,
                retrieval=retrieval,
                title=data["title"],
                code=data["code"],
                issues=issues,
                provider="offline",
                model=model,
                repair_attempted=False,
                repair_succeeded=False,
                fallback=fallback,
                offline_steps=data.get("steps"),
            )

        return self._finish(
            action="generate",
            language=language,
            title=data["title"],
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
        )

    # ------------------------------------------------------------------
    # Completion
    # ------------------------------------------------------------------
    def _normalize_completion_payload(self, payload: dict) -> dict:
        raw = payload.get("suggestions")
        if raw is not None and not isinstance(raw, list):
            raise LLMError("模型响应的 suggestions 不是数组。")
        suggestions = []
        for item in raw or []:
            if not isinstance(item, dict):
                continue
            # Do not strip leading whitespace: indentation is part of the
            # insertable text. Only reject whitespace-only suggestions.
            text = str(item.get("text") or "")
            if not text.strip():
                continue
            suggestions.append(
                {
                    "label": str(item.get("label") or "补全").strip(),
                    "text": text,
                    "detail": str(item.get("detail") or "").strip(),
                }
            )
            if len(suggestions) >= 3:
                break
        return {
            "completion": suggestions[0]["text"] if suggestions else "",
            "suggestions": suggestions,
            "naming_tips": _string_list(payload.get("naming_tips"), 2),
        }

    def _contextual_chat_completion(
        self,
        prefix: str,
        suffix: str,
        context: str,
        file_path: str,
        language: str,
    ) -> tuple[dict, str, str, list[str], bool]:
        warnings: list[str] = []
        if self.settings.active_provider == "llm":
            try:
                system, user = prompts.build_contextual_completion_messages(
                    prefix, suffix, context, file_path, language
                )
                payload, result = self._llm_json(
                    system,
                    user,
                    task="complete",
                    warnings=warnings,
                )
                data = self._normalize_completion_payload(payload)
                data.update(
                    {
                        "language": language,
                        "language_label": language_label(language),
                        "from_template": False,
                    }
                )
                return data, "llm", result.model, warnings, False
            except LLMError as exc:
                self._fallback_warning(warnings, exc)
        data = complete_offline(prefix, language)
        self._offline_warnings("complete", warnings)
        return data, "offline", OFFLINE_MODEL, warnings, True

    def complete(self, code: str, language: str) -> tuple[dict, dict]:
        started = time.perf_counter()
        language = self._resolve_language(language, code, code)
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        provider = "offline"
        model = OFFLINE_MODEL
        data: dict | None = None

        if self.settings.active_provider == "llm":
            try:
                system, user = prompts.build_completion_messages(code, language)
                payload, result = self._llm_json(
                    system,
                    user,
                    task="complete",
                    warnings=warnings,
                )
                data = self._normalize_completion_payload(payload)
                provider = "llm"
                model = result.model
                data.update(
                    {
                        "language": language,
                        "language_label": language_label(language),
                        "from_template": False,
                    }
                )
            except LLMError as exc:
                self._fallback_warning(warnings, exc)
                fallback = True
                data = None

        if data is None:
            data = complete_offline(code, language)
            if not data.get("suggestions"):
                self._add_warning(
                    warnings,
                    "离线演示引擎没有足够上下文推断补全内容；配置大模型后可获得更智能的补全。",
                )
            self._offline_warnings("complete", warnings)

        suffix = (code or "").strip().splitlines()[-1] if (code or "").strip() else ""
        title = f"智能补全：{snippet_title(suffix or code)}"
        return self._finish(
            action="complete",
            language=language,
            title=title,
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
        )

    def index_workspace(
        self, root: str, files: list[dict], replace: bool = True
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        root = (root or "default").strip()
        if replace or root not in self.workspace_indexes:
            index = WorkspaceIndex(self.settings, self.embedding_ranker)
        else:
            index = self.workspace_indexes[root]
        stats = index.update(files, replace=replace)
        self.workspace_indexes[root] = index
        while len(self.workspace_indexes) > 8:
            oldest = next(iter(self.workspace_indexes))
            if oldest == root:
                break
            self.workspace_indexes.pop(oldest, None)
        if self.embedding_ranker.enabled and getattr(self.embedding_ranker, "_model", None) is None:
            threading.Thread(target=self.embedding_ranker.warm, daemon=True).start()
        if self.settings.fim_enabled:
            threading.Thread(target=self.fim.warm, daemon=True).start()
        data = {
            "root": root,
            "files": stats["files"],
            "chunks": stats["chunks"],
            "symbols": stats["symbols"],
            "import_edges": stats["import_edges"],
            "call_edges": stats.get("call_edges", 0),
            "call_edges_name_only": stats.get("call_edges_name_only", 0),
            "call_edges_ambiguous": stats.get("call_edges_ambiguous", 0),
            "embedding": stats["embedding"],
            "files_indexed": [item.get("path", "") for item in files],
        }
        meta = self._meta("offline", "tree-sitter+embedding", started, warnings, False)
        return data, meta

    def workspace_context(
        self,
        root: str,
        file_path: str,
        query: str,
        top_k: int = 5,
        max_chars: int = 4000,
    ) -> str:
        index = self.workspace_indexes.get((root or "default").strip())
        if index is None or not (query or "").strip():
            return ""
        relative = file_path.replace("\\", "/")
        normalized_root = (root or "").replace("\\", "/").rstrip("/")
        if relative and normalized_root and relative.startswith(normalized_root + "/"):
            relative = relative[len(normalized_root) + 1 :]
        blocks = index.retrieve(
            query,
            "",
            file_path=relative,
            language="",
            top_k=top_k,
        )
        return index.format_context(blocks, max_chars=max_chars)

    def _completion_cache_key(
        self,
        prefix: str,
        suffix: str,
        language: str,
        file_path: str,
        root: str,
        index,
        max_tokens: int = 0,
    ) -> str:
        import hashlib
        import json

        model = self.settings.fim_model if self.settings.fim_enabled else self.settings.model_for("complete")
        payload = {
            "prefix": prefix,
            "suffix": suffix,
            "language": language,
            "file_path": file_path,
            "root": root,
            "index_revision": getattr(index, "revision", 0),
            "model": model,
            "fim": self.settings.fim_enabled,
            "max_tokens": max_tokens or self.settings.fim_max_tokens,
        }
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()

    def _completion_cache_context(
        self,
        suffix: str,
        language: str,
        file_path: str,
        root: str,
        index,
        max_tokens: int = 0,
    ) -> str:
        """Hash everything except the prefix, for prefix-patch reuse."""
        import hashlib
        import json

        model = self.settings.fim_model if self.settings.fim_enabled else self.settings.model_for("complete")
        payload = {
            "suffix": suffix,
            "language": language,
            "file_path": file_path,
            "root": root,
            "index_revision": getattr(index, "revision", 0),
            "model": model,
            "fim": self.settings.fim_enabled,
            "max_tokens": max_tokens or self.settings.fim_max_tokens,
        }
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode("utf-8")).hexdigest()

    def completion(
        self,
        prefix: str,
        suffix: str = "",
        language: str = "python",
        file_path: str = "",
        root: str = "",
        max_tokens: int = 0,
        stream_callback=None,
        cancel_event=None,
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        language = self._resolve_language(language, prefix, prefix)
        root = (root or "default").strip()
        index = self.workspace_indexes.get(root)
        relative_path = file_path.replace("\\", "/")
        if relative_path and root and relative_path.startswith(root.replace("\\", "/").rstrip("/") + "/"):
            relative_path = relative_path[len(root.replace("\\", "/").rstrip("/")) + 1 :]
        cache_key = self._completion_cache_key(
            prefix, suffix, language, relative_path, root, index, max_tokens
        )
        cache_context = self._completion_cache_context(
            suffix, language, relative_path, root, index, max_tokens
        )
        cached = self.completion_cache.get(cache_key)
        if cached is not None:
            cached = dict(cached)
            cached["cache_hit"] = True
            if str(cached.get("completion") or "").strip():
                self.completion_stats.shown(str(cached.get("mode") or "cache"))
            provider = "llm" if cached.get("mode") == "fim" or self.settings.active_provider == "llm" else "offline"
            meta = self._meta(
                provider,
                str(cached.get("model") or ""),
                started,
                ["命中补全缓存。"],
                str(cached.get("mode") or "") != "fim",
            )
            if stream_callback is not None:
                stream_callback("replace", str(cached.get("completion") or ""))
            return cached, meta
        patch = self.completion_cache.get_patch(
            prefix, suffix, cache_context, max_typed=8
        )
        if patch is not None:
            if str(patch.get("completion") or "").strip():
                self.completion_stats.shown(str(patch.get("mode") or "cache"))
            provider = "llm" if patch.get("mode") == "fim" or self.settings.active_provider == "llm" else "offline"
            meta = self._meta(
                provider,
                str(patch.get("model") or ""),
                started,
                ["命中补全补丁缓存（基于前缀扩展）。"],
                str(patch.get("mode") or "") != "fim",
            )
            if stream_callback is not None:
                stream_callback("replace", str(patch.get("completion") or ""))
            return patch, meta
        context = build_completion_context(
            index,
            prefix,
            suffix,
            file_path=relative_path,
            language=language,
            top_k=5,
            max_chars=self.settings.fim_context_chars,
        )
        blocks = context["blocks"]
        context_summary = [
            {
                "path": block["path"],
                "symbol": block["symbol"],
                "start_line": block["start_line"],
                "end_line": block["end_line"],
                "score": block["score"],
                "sources": block["sources"],
            }
            for block in blocks
        ]
        stats = index.stats() if index is not None else {}
        streamed_text = ""
        if self.settings.fim_enabled:
            try:
                if stream_callback is None:
                    result = self.fim.complete(
                        prefix,
                        suffix,
                        context["text"],
                        file_path=relative_path,
                        language=language,
                        max_tokens=max_tokens or None,
                    )
                    text = result.text
                    model = result.model
                else:
                    raw_parts: list[str] = []
                    model = self.settings.fim_model
                    for chunk in self.fim.stream_complete(
                        prefix,
                        suffix,
                        context["text"],
                        file_path=relative_path,
                        language=language,
                        max_tokens=max_tokens or None,
                        cancel_event=cancel_event,
                    ):
                        if cancel_event is not None and cancel_event.is_set():
                            raise FimError("FIM 补全已取消。", cancelled=True)
                        if chunk.text:
                            raw_parts.append(chunk.text)
                            cleaned = clean_completion("".join(raw_parts), suffix)
                            if cleaned.strip() and looks_like_explanation(cleaned):
                                raise FimError("FIM 模型返回了说明文字，而不是可插入代码。")
                            if cleaned.startswith(streamed_text):
                                delta = cleaned[len(streamed_text) :]
                                if delta:
                                    stream_callback("delta", delta)
                                streamed_text = cleaned
                            else:
                                stream_callback("replace", cleaned)
                                streamed_text = cleaned
                        if chunk.done:
                            model = chunk.model or model
                    text = streamed_text
                    if not text.strip():
                        raise FimError("FIM 模型返回空补全。")
                data = {
                    "completion": text,
                    "mode": "fim",
                    "model": model,
                    "language": language,
                    "language_label": language_label(language),
                    "context_used": context_summary,
                    "context_chars": context["chars"],
                    "index": stats,
                }
                if text.strip():
                    self.completion_stats.shown("fim")
                    self.completion_cache.set(
                        cache_key,
                        data,
                        prefix=prefix,
                        suffix=suffix,
                        context=cache_context,
                    )
                meta = self._meta("llm", model, started, warnings, False)
                return data, meta
            except FimError as exc:
                if getattr(exc, "cancelled", False) or (
                    cancel_event is not None and cancel_event.is_set()
                ):
                    raise
                if stream_callback is not None and streamed_text:
                    stream_callback("replace", "")
                self._add_warning(warnings, f"FIM 补全失败，已回退到指令模型：{exc}")
        else:
            self._add_warning(warnings, "FIM 补全未启用，已回退到指令模型补全。")
        data, provider, model, fallback_warnings, offline = self._contextual_chat_completion(
            prefix, suffix, context["text"], relative_path, language
        )
        warnings.extend(fallback_warnings)
        data["mode"] = "offline" if provider == "offline" else "chat-fallback"
        data["model"] = model
        data["context_used"] = context_summary if provider == "llm" else []
        data["context_chars"] = context["chars"] if provider == "llm" else 0
        data["index"] = stats
        if str(data.get("completion") or "").strip():
            self.completion_stats.shown(data["mode"])
            if data["mode"] == "fim" or not self.settings.fim_enabled:
                self.completion_cache.set(
                    cache_key,
                    data,
                    prefix=prefix,
                    suffix=suffix,
                    context=cache_context,
                )
        if stream_callback is not None:
            stream_callback("replace", str(data.get("completion") or ""))
        meta = self._meta(provider, model, started, warnings, True)
        return data, meta

    def completion_cache_info(self, clear: bool = False) -> tuple[dict, dict]:
        started = time.perf_counter()
        if clear:
            self.completion_cache.clear()
        data = dict(self.completion_cache.info())
        data["cleared"] = bool(clear)
        return data, self._meta("offline", "completion-cache", started, [], False)

    def completion_feedback(
        self, accepted: bool = True, mode: str = "", model: str = ""
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        if accepted:
            self.completion_stats.accepted(mode)
        data = self.completion_stats.snapshot()
        return data, self._meta("offline", "keep-rate", started, [], False)

    # ------------------------------------------------------------------
    # Review
    # ------------------------------------------------------------------
    def _normalize_llm_issue(self, raw: dict) -> dict | None:
        if not isinstance(raw, dict):
            return None
        title = str(raw.get("title") or "").strip()
        message = str(raw.get("message") or "").strip()
        if not title or not message:
            return None
        severity = str(raw.get("severity") or "info").lower()
        if severity not in ALLOWED_SEVERITIES:
            severity = "info"
        return {
            "severity": severity,
            "line": max(0, _as_int(raw.get("line"), 0)),
            "category": str(raw.get("category") or "general").strip() or "general",
            "title": title[:160],
            "message": message[:600],
            "suggestion": str(raw.get("suggestion") or "").strip()[:800],
            "source": "llm",
        }

    @staticmethod
    def _tokens(text: str) -> set[str]:
        lowered = (text or "").lower()
        words = set(re.findall(r"[a-z0-9_]{2,}", lowered))
        chinese = re.findall(r"[\u4e00-\u9fff]", lowered)
        words.update(
            chinese[index] + chinese[index + 1]
            for index in range(len(chinese) - 1)
        )
        return words

    def _is_duplicate_issue(self, left: dict, right: dict) -> bool:
        if left.get("line") != right.get("line"):
            return False
        if (left.get("category") or "").lower() != (right.get("category") or "").lower():
            return False
        left_title = (left.get("title") or "").lower()
        right_title = (right.get("title") or "").lower()
        if not left_title or not right_title:
            return False
        if left_title in right_title or right_title in left_title:
            return True
        left_tokens = self._tokens(left_title)
        right_tokens = self._tokens(right_title)
        if not left_tokens or not right_tokens:
            return False
        return len(left_tokens & right_tokens) / len(left_tokens | right_tokens) >= 0.6

    def _merge_issues(self, static_issues: list[dict], extra: list[dict]) -> list[dict]:
        merged = list(static_issues)
        for issue in extra:
            if any(self._is_duplicate_issue(existing, issue) for existing in merged):
                continue
            merged.append(issue)
        return sort_issues(dedupe_issues(merged))

    @staticmethod
    def _validate_review_payload(payload: dict) -> dict:
        """Required review fields; failure is retryable through the fallback chain."""
        if not isinstance(payload, dict):
            raise LLMError("模型响应不是 JSON 对象。", kind="schema")
        if not isinstance(payload.get("extra_issues"), list):
            raise LLMError("模型响应缺少 extra_issues 数组。", kind="schema")
        if not str(payload.get("summary") or "").strip():
            raise LLMError("模型响应缺少 summary。", kind="schema")
        return payload

    def review(
        self,
        code: str,
        language: str,
        project_context: str = "",
        file_path: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        language = self._resolve_language(language, code, code)
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        provider = "offline"
        model = OFFLINE_MODEL
        provider_id = ""
        attempts: list[dict] = []
        fallback_used = False
        static = review_code(code, language)
        tool_issues = run_static_tools(code, language)
        if tool_issues:
            merged_static = sort_issues(dedupe_issues(list(static["issues"]) + tool_issues))
            static["issues"] = merged_static
            static["score"] = calculate_score(merged_static)
            static["summary"] = build_static_summary(merged_static)
            static["metrics"]["external_tool_issues"] = len(tool_issues)
            static["notes"] = str(static.get("notes") or "") + " 已运行可用的 ruff / Node 语法检查。"
        static["language"] = language
        static["language_label"] = language_label(language)
        data = static

        if self.settings.active_provider == "llm":
            try:
                retrieval = retrieve_knowledge(
                    " ".join(item["title"] for item in static["issues"])
                    + "\n"
                    + code[:800],
                    language,
                )
                system, user = prompts.build_review_messages(
                    code,
                    language,
                    static["issues"],
                    format_knowledge(retrieval),
                    project_context,
                )
                payload, result = self._llm_json(
                    system,
                    user,
                    task="review",
                    validate=self._validate_review_payload,
                    warnings=warnings,
                )
                extra_issues = [
                    issue
                    for issue in (
                        self._normalize_llm_issue(item)
                        for item in payload.get("extra_issues", [])
                    )
                    if issue
                ]
                summary = str(payload.get("summary") or "").strip()
                merged = self._merge_issues(static["issues"], extra_issues)
                optimizations = list(static["optimizations"])
                for item in _string_list(payload.get("optimizations"), 8):
                    if item not in optimizations:
                        optimizations.append(item)
                data = {
                    "score": calculate_score(merged),
                    "summary": summary,
                    "issues": merged,
                    "optimizations": optimizations,
                    "metrics": static["metrics"],
                    "notes": (
                        static["notes"]
                        + " 语义级补充由模型生成，请结合测试和人工审查复核。"
                    ),
                    "refactor_note": str(payload.get("refactor_note") or "").strip(),
                    "language": language,
                    "language_label": language_label(language),
                }
                provider = "llm"
                model = result.model
                provider_id = str(result.provider or "")
                attempts = list(result.attempts)
                fallback_used = bool(result.fallback_used)
            except LLMError as exc:
                attempts = list(getattr(exc, "attempts", []) or [])
                fallback_used = any(item.get("attempt", 1) > 1 for item in attempts)
                self._fallback_warning(warnings, exc)
                fallback = True
                data = static

        if provider == "offline":
            self._offline_warnings("review", warnings)
            data = static
            data["language"] = language
            data["language_label"] = language_label(language)
            data["refactor_note"] = ""

        data["file_path"] = file_path
        for issue in data.get("issues", []):
            if isinstance(issue, dict):
                issue["file"] = file_path
        title = f"代码审查：{snippet_title(code)}"
        return self._finish(
            action="review",
            language=language,
            title=title,
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
            attempts=attempts,
            fallback_used=fallback_used,
            provider_id=provider_id,
        )

    # ------------------------------------------------------------------
    # Explanation
    # ------------------------------------------------------------------
    def explain(
        self,
        code: str,
        language: str,
        project_context: str = "",
        file_path: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        language = self._resolve_language(language, code, code)
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        provider = "offline"
        model = OFFLINE_MODEL
        data: dict | None = None

        if self.settings.active_provider == "llm":
            try:
                system, user = prompts.build_explain_messages(code, language, project_context)
                payload, result = self._llm_json(
                    system, user, task="explain", warnings=warnings
                )
                summary = str(payload.get("summary") or "").strip()
                if not summary:
                    raise LLMError("模型响应缺少 summary。")
                points = []
                for item in payload.get("points", []) if isinstance(payload.get("points"), list) else []:
                    if not isinstance(item, dict):
                        continue
                    text = str(item.get("text") or "").strip()
                    if text:
                        points.append({"line": max(0, _as_int(item.get("line"), 0)), "text": text})
                    if len(points) >= 8:
                        break
                data = {
                    "summary": summary,
                    "points": points,
                    "complexity": str(payload.get("complexity") or "").strip(),
                    "language": language,
                    "language_label": language_label(language),
                }
                provider = "llm"
                model = result.model
            except LLMError as exc:
                self._fallback_warning(warnings, exc)
                fallback = True
                data = None

        if data is None:
            data = explain_offline(code, language)
            self._offline_warnings("explain", warnings)

        data["file_path"] = file_path
        for point in data.get("points", []):
            if isinstance(point, dict):
                point["file"] = file_path
        title = f"代码解释：{snippet_title(code)}"
        return self._finish(
            action="explain",
            language=language,
            title=title,
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
        )

    # ------------------------------------------------------------------
    # Quick ask (inline chat)
    # ------------------------------------------------------------------
    def _offline_ask_data(self, language: str, code: str, warnings: list[str]) -> dict:
        if code.strip():
            base = explain_offline(code, language)
            answer = str(base.get("summary") or "").strip()
            points = [
                str(item.get("text") or "").strip()
                for item in base.get("points", [])
                if isinstance(item, dict) and str(item.get("text") or "").strip()
            ][:6]
            if not answer:
                answer = "当前离线模式只能做结构解释，无法回答这个开放问题。"
        else:
            answer = "当前离线模式无法回答开放式问题。请配置大模型，或在打开代码后使用解释、审查、测试、文档或诊断。"
            points = []
        self._offline_warnings("ask", warnings)
        return {
            "answer": answer,
            "points": points,
            "language": language,
            "language_label": language_label(language),
        }

    def ask(
        self,
        question: str,
        language: str = "auto",
        code: str = "",
        project_context: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        language = self._resolve_language(language, question, code)
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        provider = "offline"
        model = OFFLINE_MODEL
        data: dict | None = None

        if self.settings.active_provider == "llm":
            try:
                system, user = prompts.build_ask_messages(
                    question, code, language, project_context
                )
                payload, result = self._llm_json(
                    system, user, max_tokens=2400, task="ask", warnings=warnings
                )
                answer = str(payload.get("answer") or "").strip()
                if not answer:
                    raise LLMError("模型响应缺少 answer。")
                points = _string_list(payload.get("points"), 6)
                data = {
                    "answer": answer,
                    "points": points,
                    "language": language,
                    "language_label": language_label(language),
                }
                provider = "llm"
                model = result.model
            except LLMError as exc:
                self._fallback_warning(warnings, exc)
                fallback = True
                data = None

        if data is None:
            data = self._offline_ask_data(language, code, warnings)

        title = f"快捷问答：{snippet_title(question, 36)}"
        return self._finish(
            action="ask",
            language=language,
            title=title,
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
        )

    def ask_stream(
        self,
        question: str,
        language: str = "auto",
        code: str = "",
        project_context: str = "",
        cancel_event=None,
    ):
        """Yield delta/result events for a plain-text streaming chat answer.

        The primary LLM route is streamed.  If it fails before producing any
        text, the normal ask pipeline is used, preserving its route chain,
        JSON schema, points and offline fallback.  If a stream breaks after
        text has already been sent, the partial answer is returned with a
        warning instead of duplicating text from another model.
        """
        started = time.perf_counter()
        language = self._resolve_language(language, question, code)
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        title = f"快捷问答：{snippet_title(question, 36)}"
        if self.settings.active_provider != "llm" or not self.settings.any_llm_ready:
            data = self._offline_ask_data(language, code, warnings)
            data, meta = self._finish(
                action="ask",
                language=language,
                title=title,
                data=data,
                provider="offline",
                model=OFFLINE_MODEL,
                started=started,
                warnings=warnings,
                fallback=fallback,
            )
            yield {"event": "delta", "text": str(data.get("answer") or "")}
            yield {"event": "result", "data": data, "meta": meta}
            return

        chain = self.settings.route_chain("ask")
        if not chain:
            data, meta = self.ask(question, language, code, project_context)
            yield {"event": "delta", "text": str(data.get("answer") or "")}
            yield {"event": "result", "data": data, "meta": meta}
            return
        route = chain[0]
        started_attempt: float | None = None
        stream_attempt: dict | None = None
        text_parts: list[str] = []
        streamed = False
        actual_model = str(route.get("model") or "")
        provider_id = str(route.get("provider_id") or route.get("provider") or "")
        try:
            if cancel_event is not None and cancel_event.is_set():
                raise LLMError("请求已取消。", kind="cancelled")
            limit_error = self._llm_limit_error()
            if limit_error is not None:
                raise limit_error
            system, user = prompts.build_ask_messages(
                question, code, language, project_context, plain_text=True
            )
            started_attempt = time.perf_counter()
            prompt_tokens = 0
            completion_tokens = 0
            stream = self.llm.stream_chat(
                system=system,
                user=user,
                json_mode=False,
                max_tokens=2400,
                model=route["model"],
                base_url=route["base_url"],
                api_key=route["api_key"],
                api_style=route["api_style"],
                proxy=route["proxy"],
                extra_body=route.get("extra_body"),
                include_usage=True,
                cancel_event=cancel_event,
            )
            for chunk in stream:
                if cancel_event is not None and cancel_event.is_set():
                    raise LLMError("请求已取消。", kind="cancelled")
                if chunk.text:
                    streamed = True
                    text_parts.append(chunk.text)
                    yield {"event": "delta", "text": chunk.text}
                if chunk.done:
                    if chunk.model:
                        actual_model = chunk.model
                    prompt_tokens = int(chunk.prompt_tokens or 0)
                    completion_tokens = int(chunk.completion_tokens or 0)
            answer = "".join(text_parts).strip()
            if not answer:
                raise LLMError("模型返回了空内容。", kind="empty")
            stream_attempt = self._attempt_record(
                0,
                route,
                None,
                started_attempt,
                SimpleNamespace(
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                ),
            )
            self._record_llm_attempt("ask", stream_attempt, warnings)
            data = {
                "answer": answer,
                "points": [],
                "language": language,
                "language_label": language_label(language),
            }
            data, meta = self._finish(
                action="ask",
                language=language,
                title=title,
                data=data,
                provider="llm",
                model=actual_model or str(route.get("model") or ""),
                started=started,
                warnings=warnings,
                fallback=False,
                attempts=[stream_attempt],
                provider_id=provider_id,
            )
            yield {"event": "result", "data": data, "meta": meta}
            return
        except LLMError as exc:
            if started_attempt is not None:
                stream_attempt = self._attempt_record(0, route, exc, started_attempt)
                self._record_llm_attempt("ask", stream_attempt, warnings)
            if exc.kind == "cancelled" or (
                cancel_event is not None and cancel_event.is_set()
            ):
                return
            detail = redact_secrets(" ".join(str(exc).split()))[:200]
            if streamed:
                partial = "".join(text_parts).strip()
                if partial:
                    self._add_warning(warnings, f"流式回答中断：{detail}")
                    data = {
                        "answer": partial,
                        "points": [],
                        "language": language,
                        "language_label": language_label(language),
                        "status": "warn",
                    }
                    data, meta = self._finish(
                        action="ask",
                        language=language,
                        title=title,
                        data=data,
                        provider="llm",
                        model=actual_model or str(route.get("model") or ""),
                        started=started,
                        warnings=warnings,
                        fallback=False,
                        attempts=[stream_attempt] if stream_attempt else [],
                        provider_id=provider_id,
                    )
                    yield {"event": "result", "data": data, "meta": meta}
                    return
            # Fall back to the full non-streaming pipeline.  This keeps the
            # route chain, JSON response shape, points and offline fallback.
            data, meta = self.ask(question, language, code, project_context)
            merged = list(meta.get("warnings") or [])
            reason = f"流式回答不可用，已回退到非流式：{detail}"
            if reason not in merged:
                merged.insert(0, reason)
            meta["warnings"] = merged
            if stream_attempt is not None:
                meta["attempts"] = [stream_attempt, *list(meta.get("attempts") or [])]
            yield {"event": "delta", "text": str(data.get("answer") or "")}
            yield {"event": "result", "data": data, "meta": meta}

    # ------------------------------------------------------------------
    # Unit tests
    # ------------------------------------------------------------------
    def tests(
        self,
        code: str,
        language: str,
        requirement: str = "",
        project_context: str = "",
        file_path: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        language = self._resolve_language(language, requirement or code, code)
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        provider = "offline"
        model = OFFLINE_MODEL
        data: dict | None = None

        if self.settings.active_provider == "llm":
            try:
                system, user = prompts.build_tests_messages(
                    code, language, requirement, project_context, file_path
                )
                payload, result = self._llm_json(
                    system, user, max_tokens=3200, task="tests", warnings=warnings
                )
                test_code = _strip_fenced_code(payload.get("test_code"))
                if not test_code:
                    raise LLMError("模型响应缺少 test_code。")
                if language == "python" and _looks_like_python_syntax_error(test_code):
                    raise LLMError("模型生成的 Python 测试存在语法错误。")
                framework = str(payload.get("framework") or "").strip()
                how_to_run = str(payload.get("how_to_run") or "").strip()
                if not framework or not how_to_run:
                    raise LLMError("模型响应缺少 framework 或 how_to_run。")
                data = {
                    "title": str(payload.get("title") or "单元测试").strip(),
                    "test_code": test_code,
                    "framework": framework,
                    "cases": _string_list(payload.get("cases"), 10),
                    "how_to_run": how_to_run,
                    "task": detect_task(requirement) or "llm",
                    "from_template": False,
                    "notes": str(payload.get("notes") or "").strip(),
                    "language": language,
                    "language_label": language_label(language),
                }
                provider = "llm"
                model = result.model
            except LLMError as exc:
                self._fallback_warning(warnings, exc)
                fallback = True
                data = None

        if data is None:
            data = generate_tests_offline(code, language, requirement)
            self._offline_warnings("tests", warnings)
            data["language"] = language
            data["language_label"] = language_label(language)
            if not data.get("from_template"):
                self._add_warning(
                    warnings,
                    "离线测试只是骨架，请补充真实输入与断言，或配置大模型后重新生成。",
                )

        data["file_path"] = file_path
        return self._finish(
            action="tests",
            language=language,
            title=data["title"],
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
        )

    # ------------------------------------------------------------------
    # API docs
    # ------------------------------------------------------------------
    def docs(
        self,
        code: str,
        language: str,
        project_context: str = "",
        file_path: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        language = self._resolve_language(language, code, code)
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        provider = "offline"
        model = OFFLINE_MODEL
        data: dict | None = None

        if self.settings.active_provider == "llm":
            try:
                system, user = prompts.build_docs_messages(code, language, project_context)
                payload, result = self._llm_json(
                    system, user, max_tokens=3200, task="docs", warnings=warnings
                )
                markdown = str(payload.get("doc_markdown") or "").strip()
                if not markdown:
                    raise LLMError("模型响应缺少 doc_markdown。")
                data = {
                    "title": str(payload.get("title") or "API 文档").strip(),
                    "doc_markdown": markdown,
                    "format": "markdown",
                    "api_count": max(0, _as_int(payload.get("api_count"), 0)),
                    "notes": str(payload.get("notes") or "").strip(),
                    "language": language,
                    "language_label": language_label(language),
                }
                provider = "llm"
                model = result.model
            except LLMError as exc:
                self._fallback_warning(warnings, exc)
                fallback = True
                data = None

        if data is None:
            data = generate_docs_offline(code, language)
            self._offline_warnings("docs", warnings)
            data["language_label"] = language_label(language)

        data["file_path"] = file_path
        return self._finish(
            action="docs",
            language=language,
            title=data["title"],
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
        )

    # ------------------------------------------------------------------
    # Error diagnosis
    # ------------------------------------------------------------------
    def _normalize_diagnose_payload(self, payload: dict, code: str) -> dict:
        summary = str(payload.get("summary") or "").strip()
        if not summary:
            raise LLMError("模型响应缺少 summary。")
        raw_causes = payload.get("likely_causes")
        if not isinstance(raw_causes, list) or not raw_causes:
            raise LLMError("模型响应缺少 likely_causes。")
        causes = []
        for item in raw_causes[:4]:
            if not isinstance(item, dict):
                continue
            cause = str(item.get("cause") or "").strip()
            explanation = str(item.get("explanation") or "").strip()
            if not cause:
                continue
            confidence = max(0.0, min(1.0, _as_float(item.get("confidence"), 0.5)))
            causes.append(
                {
                    "cause": cause,
                    "confidence": confidence,
                    "explanation": explanation or "模型未提供进一步说明。",
                }
            )
        if not causes:
            raise LLMError("模型响应中没有可用的 likely_causes。")
        example = None
        example_files: list[dict] = []
        raw_example = payload.get("example")
        if isinstance(raw_example, dict):
            before = str(raw_example.get("before") or "").strip()
            after = str(raw_example.get("after") or "").strip()
            if before and after:
                example = {"before": before, "after": after}
            raw_files = raw_example.get("files")
            if isinstance(raw_files, list):
                for item in raw_files[:8]:
                    if not isinstance(item, dict):
                        continue
                    file_value = str(item.get("file") or "").strip()
                    before = str(item.get("before") or "").strip()
                    after = str(item.get("after") or "").strip()
                    if not before or not after:
                        continue
                    example_files.append(
                        {
                            "file": file_value,
                            "function": str(item.get("function") or "").strip()[:160],
                            "line": max(0, _as_int(item.get("line"), 0)),
                            "before": before,
                            "after": after,
                        }
                    )
        error_path = []
        raw_path = payload.get("error_path")
        if isinstance(raw_path, list):
            for item in raw_path[:6]:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title") or "").strip()
                detail = str(item.get("detail") or "").strip()
                evidence = str(item.get("evidence") or "").strip()
                if title and detail:
                    error_path.append(
                        {"title": title, "detail": detail, "evidence": evidence[:400]}
                    )
        if not error_path:
            error_path = [
                {
                    "title": cause["cause"],
                    "detail": cause["explanation"],
                    "evidence": "",
                }
                for cause in causes[:3]
            ]
        beginner_tip = str(payload.get("beginner_tip") or "").strip()
        verification = _string_list(payload.get("verification"), 6)
        checklist = _string_list(payload.get("checklist"), 8)
        if not verification:
            verification = [
                "重新运行触发错误的命令，确认原来的错误消失。",
                "补充一个最小回归用例，确保修复没有引入新问题。",
            ]
        if not beginner_tip:
            beginner_tip = "先只改一处，再重新编译或运行；用新的错误信息验证你的假设。"
        focus_line = _as_int(payload.get("focus_line"), 0)
        focus_code = None
        if focus_line > 0 and code:
            lines = code.splitlines()
            if focus_line <= len(lines):
                focus_code = lines[focus_line - 1].strip()[:200]
        return {
            "summary": summary,
            "likely_causes": causes,
            "error_path": error_path,
            "fixes": _string_list(payload.get("fixes"), 8),
            "example": example,
            "example_files": example_files,
            "beginner_tip": beginner_tip,
            "verification": verification,
            "checklist": checklist,
            "focus_line": focus_line if focus_line > 0 else None,
            "focus_code": focus_code,
            "rule_id": "llm",
        }

    def locate_error(self, error: str, root: str = "") -> tuple[dict, dict]:
        """Parse traceback frames and collect source context; no model call."""
        started = time.perf_counter()
        data = locate_error_from_traceback(error, root or "")
        meta = self._meta("offline", "traceback-locator", started, [], False)
        return data, meta

    @staticmethod
    def _validate_diagnose_payload(payload: dict) -> dict:
        """Required diagnose fields; failure is retryable through the fallback chain."""
        if not isinstance(payload, dict):
            raise LLMError("模型响应不是 JSON 对象。", kind="schema")
        if not str(payload.get("summary") or "").strip():
            raise LLMError("模型响应缺少 summary。", kind="schema")
        causes = payload.get("likely_causes")
        if not isinstance(causes, list) or not any(
            isinstance(item, dict) and str(item.get("cause") or "").strip()
            for item in causes
        ):
            raise LLMError("模型响应缺少 likely_causes。", kind="schema")
        return payload

    def diagnose(
        self,
        error: str,
        code: str,
        language: str,
        project_context: str = "",
        *,
        root: str = "",
        file_path: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        if language == "auto":
            language = self._detect_error_language(error)
            if not detect_language(error) and code:
                language = detect_language_from_code(code) or language
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        provider = "offline"
        model = OFFLINE_MODEL
        provider_id = ""
        attempts: list[dict] = []
        fallback_used = False
        offline = diagnose_offline(error, code, language)
        data = offline

        if self.settings.active_provider == "llm":
            try:
                hint = (
                    f"{offline['summary']}\n"
                    f"规则命中：{offline.get('rule_id', 'generic')}\n"
                    f"建议先检查：{'; '.join(offline.get('fixes', [])[:3])}"
                )
                system, user = prompts.build_diagnose_messages(
                    error, code, language, hint, project_context
                )
                payload, result = self._llm_json(
                    system,
                    user,
                    max_tokens=2400,
                    task="diagnose",
                    validate=self._validate_diagnose_payload,
                    warnings=warnings,
                )
                data = self._normalize_diagnose_payload(payload, code)
                if data["focus_line"] is None:
                    data["focus_line"] = offline.get("focus_line")
                    data["focus_code"] = offline.get("focus_code")
                data.update(
                    {
                        "language": language,
                        "language_label": language_label(language),
                    }
                )
                provider = "llm"
                model = result.model
                provider_id = str(result.provider or "")
                attempts = list(result.attempts)
                fallback_used = bool(result.fallback_used)
            except LLMError as exc:
                attempts = list(getattr(exc, "attempts", []) or [])
                fallback_used = any(item.get("attempt", 1) > 1 for item in attempts)
                self._fallback_warning(warnings, exc)
                fallback = True
                data = offline

        if provider == "offline":
            self._offline_warnings("diagnose", warnings)
            data = offline
            data["language"] = language

        self._attach_diagnose_locations(
            data,
            error=error,
            root=root,
            file_path=file_path,
            code=code,
            language=language,
        )
        title = f"错误诊断：{snippet_title(error, 36)}"
        return self._finish(
            action="diagnose",
            language=language,
            title=title,
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
            attempts=attempts,
            fallback_used=fallback_used,
            provider_id=provider_id,
        )

    # ------------------------------------------------------------------
    # Multi-file workspace
    # ------------------------------------------------------------------
    def _normalize_workspace_llm_issue(
        self, raw: dict, allowed_files: set[str]
    ) -> dict | None:
        if not isinstance(raw, dict):
            return None
        file_path = str(raw.get("file") or "").replace("\\", "/").strip()
        while file_path.startswith("./"):
            file_path = file_path[2:]
        if file_path not in allowed_files:
            return None
        title = " ".join(str(raw.get("title") or "").split()).strip()
        message = " ".join(str(raw.get("message") or "").split()).strip()
        if not title or not message:
            return None
        severity = str(raw.get("severity") or "medium").lower()
        if severity not in ALLOWED_SEVERITIES:
            severity = "medium"
        related = [
            str(item).replace("\\", "/")
            for item in (raw.get("related_files") or [])
            if str(item).replace("\\", "/") in allowed_files
            and str(item).replace("\\", "/") != file_path
        ]
        return {
            "severity": severity,
            "file": file_path,
            "line": max(0, _as_int(raw.get("line"), 0)),
            "column": 0,
            "category": str(raw.get("category") or "project")[:40],
            "rule_id": "llm.workspace",
            "title": title[:120],
            "message": message[:1000],
            "suggestion": " ".join(str(raw.get("suggestion") or "").split())[:1000],
            "source": "llm",
            "scope": "project",
            "related_files": list(dict.fromkeys(related))[:6],
        }

    def file_identity(
        self, path: str, content: str, language_id: str = ""
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        data = evaluate_file_identity(path, content, language_id)
        data["active_mismatch"] = bool(
            data.get("mismatch") and not data.get("language_id_matches")
        )
        meta = self._meta(
            provider="offline",
            model="file-identity-rules",
            started=started,
            warnings=[],
            fallback=False,
        )
        return data, meta

    def symbol_outline(
        self,
        path: str,
        content: str,
        language: str = "auto",
        root: str = "",
        top_level: bool = True,
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        data = build_symbol_outline(
            path=path,
            content=content,
            language=language,
            root=root,
            top_level=top_level,
        )
        meta = self._meta("offline", "symbol-outline-rules", started, [], False)
        return data, meta

    def symbol_insight(
        self,
        path: str,
        content: str,
        language: str = "auto",
        line: int = 1,
        column: int = 1,
        root: str = "",
        symbol: str = "",
        include_diagnostics: bool = True,
        include_context: bool = True,
        include_ai: bool = False,
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        fallback = False
        index = self.workspace_indexes.get((root or "default").strip())
        data = build_symbol_insight(
            path=path,
            content=content,
            language=language,
            line=line,
            column=column,
            root=root,
            symbol_name=symbol,
            index=index,
            include_diagnostics=include_diagnostics,
            include_context=include_context,
        )
        provider = "offline"
        model = "symbol-insight-rules"
        if include_ai:
            if not data.get("found") or not data.get("symbol"):
                self._add_warning(warnings, "没有定位到可解释的符号，未调用大模型。")
                fallback = True
            elif not self.settings.any_llm_ready:
                fallback = True
                self._add_warning(
                    warnings,
                    "未配置可用的模型 API Key，AI 解读不可用；已返回确定性上下文。",
                )
            else:
                try:
                    symbol_payload = dict(data.get("symbol") or {})
                    symbol_payload["language_label"] = data.get("language_label") or ""
                    system, user = prompts.build_symbol_insight_messages(
                        symbol_payload,
                        str(symbol_payload.get("code") or ""),
                        str(data.get("language") or "python"),
                        data.get("callers") or [],
                        data.get("callees") or [],
                        data.get("diagnostics"),
                        str((data.get("context") or {}).get("text") or ""),
                    )
                    payload, result = self._llm_json(
                        system,
                        user,
                        max_tokens=1600,
                        task="symbol",
                        warnings=warnings,
                    )
                    data["ai"] = self._normalize_symbol_ai(payload)
                    data["ai"]["model"] = result.model
                    provider = "llm"
                    model = result.model
                except LLMError as exc:
                    self._fallback_warning(warnings, exc)
                    fallback = True
        meta = self._meta(provider, model, started, warnings, fallback)
        return data, meta

    def _normalize_symbol_ai(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise LLMError("模型响应不是 JSON 对象。")
        summary = str(payload.get("summary") or "").strip()
        if not summary:
            raise LLMError("模型响应缺少 summary。")
        risks: list[dict] = []
        for item in payload.get("risks") or []:
            if isinstance(item, dict):
                title = str(item.get("title") or "").strip()
                detail = str(item.get("detail") or "").strip()
                severity = str(item.get("severity") or "medium").lower()
                if severity not in {"high", "medium", "low"}:
                    severity = "medium"
                if title or detail:
                    risks.append(
                        {
                            "severity": severity,
                            "title": title or "模型标注的风险",
                            "detail": detail,
                        }
                    )
            elif str(item).strip():
                risks.append(
                    {
                        "severity": "medium",
                        "title": "模型标注的风险",
                        "detail": str(item).strip(),
                    }
                )
        return {
            "summary": summary,
            "risks": risks[:6],
            "suggestions": _string_list(payload.get("suggestions"), 8),
            "test_ideas": _string_list(payload.get("test_ideas"), 8),
        }

    def workspace_review(
        self,
        files: list[dict],
        workspace_name: str = "",
        workspace_path: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        data = analyze_workspace(files)
        data["workspace_name"] = str(workspace_name or "").strip()[:200]
        data["workspace_path"] = str(workspace_path or "").strip()[:2000]
        provider = "offline"
        model = OFFLINE_MODEL
        allowed_files = {item["path"] for item in data.get("files", [])}

        if self.settings.active_provider == "llm":
            try:
                system, user = prompts.build_workspace_messages(
                    data.get("files", []), data.get("issues", [])
                )
                payload, result = self._llm_json(
                    system,
                    user,
                    max_tokens=1800,
                    task="workspace",
                    warnings=warnings,
                )
                if not isinstance(payload.get("extra_issues"), list):
                    raise LLMError("模型响应缺少 extra_issues 数组。")
                extra = [
                    issue
                    for issue in (
                        self._normalize_workspace_llm_issue(item, allowed_files)
                        for item in payload.get("extra_issues", [])
                    )
                    if issue
                ][:6]
                if extra:
                    merged = sort_workspace_issues(
                        dedupe_workspace_issues(
                            list(data.get("issues", [])) + extra
                        )
                    )
                    data["issues"] = merged
                    data["root_causes"] = workspace_root_causes(merged)
                    data["summary"], data["score"] = workspace_summary(merged)
                    data["metrics"]["project_issue_count"] = sum(
                        1 for item in merged if item.get("scope") != "file"
                    )
                    data["metrics"]["file_issue_count"] = sum(
                        1 for item in merged if item.get("scope") == "file"
                    )
                    data["notes"] = (
                        str(data.get("notes") or "")
                        + " 语义级跨文件问题由模型补充，请结合编译/测试和人工审查确认。"
                    )
                model_summary = " ".join(
                    str(payload.get("summary") or "").split()
                ).strip()
                if model_summary:
                    data["notes"] = (
                        str(data.get("notes") or "")
                        + " 模型总结："
                        + model_summary[:240]
                    )
                provider = "llm"
                model = result.model
            except LLMError as exc:
                self._fallback_warning(warnings, exc)
                fallback = True
                provider = "offline"
                model = OFFLINE_MODEL

        if provider == "offline":
            self._offline_warnings("workspace", warnings)

        languages = data.get("languages") or []
        history_language = languages[0] if len(languages) == 1 else "mixed"
        title = f"项目检查：{len(files)} 个文件"
        if current_ui_language() == "en":
            title = translate_offline(title)
        data, meta = self._finish(
            action="workspace",
            language=history_language,
            title=title,
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
        )
        session_id = self.workspace_sessions.put(data, meta)
        response = localize_workspace_data(data, current_ui_language())
        response["session_id"] = session_id
        return response, meta

    def vivado_review(
        self,
        xpr_path: str,
        log_path: str = "",
        run_tool: bool = False,
        run_simulation: bool = False,
        run_simulation_runtime: bool = False,
        run_reports: bool = False,
        progress=None,
        cancel_event=None,
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        data = analyze_vivado_project(
            xpr_path,
            log_path,
            run_tool=run_tool,
            run_simulation=run_simulation,
            run_simulation_runtime=run_simulation_runtime,
            run_reports=run_reports,
            settings=self.settings,
            progress=progress,
            cancel_event=cancel_event,
        )
        provider = "offline"
        model = "vivado-project-doctor"
        title = f"Vivado 检查：{data.get('project', {}).get('name', '未命名工程')}"
        if current_ui_language() == "en":
            data = localize_offline(data)
            title = translate_offline(title)
        data, meta = self._finish(
            action="vivado",
            language="verilog",
            title=title,
            data=data,
            provider=provider,
            model=model,
            started=started,
            warnings=warnings,
            fallback=fallback,
        )
        return data, meta

    def vivado_implementation(self, xpr_path: str) -> tuple[dict, dict]:
        from .vivado.common import resolve_xpr_path
        from .vivado.implementation import run_vivado_implementation
        from .vivado.plain import attach_plain
        from .vivado.project import parse_xpr

        started = time.perf_counter()
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        xpr = resolve_xpr_path(
            xpr_path,
            tuple(getattr(self.settings, "vivado_project_roots", ())),
            allow_unlisted=True,
        )
        project = parse_xpr(xpr)
        result, issues = run_vivado_implementation(project, self.settings)
        data = {
            "status": "ok" if result.get("status") == "passed" else "error",
            "project": project,
            "xpr_path": str(xpr),
            "summary": result.get("summary", ""),
            "issues": issues,
            "implementation_run": result,
            "notes": (
                "综合/实现写入时使用临时项目副本；源工程没有被 Vivado 修改。"
                "运行结果来自真实 Vivado，不依赖模型。"
            ),
        }
        attach_plain(data)
        title = f"Vivado 综合/实现：{project.get('name', '未命名工程')}"
        language = current_ui_language()
        if language == "en":
            data = localize_offline(data)
            title = translate_offline(title)
        run_data = data.get("implementation_run") or {}
        from .vivado.implementation import compose_implementation_summary

        summary = compose_implementation_summary(run_data, language)
        run_data["summary"] = summary
        data["implementation_run"] = run_data
        data["summary"] = summary
        data, meta = self._finish(
            action="vivado_implementation",
            language="verilog",
            title=title,
            data=data,
            provider="offline",
            model="vivado-implementation",
            started=started,
            warnings=warnings,
            fallback=fallback,
        )
        return data, meta

    def vivado_file(
        self,
        file_path: str,
        xpr_path: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        data, _ = diagnose_file(
            file_path,
            xpr_path=xpr_path,
            settings=self.settings,
        )
        title = f"Vivado 单文件诊断：{Path(file_path).name}"
        if current_ui_language() == "en":
            data = localize_offline(data)
            title = translate_offline(title)
        data, meta = self._finish(
            action="vivado_file",
            language="verilog",
            title=title,
            data=data,
            provider="offline",
            model="vivado-file-doctor",
            started=started,
            warnings=warnings,
            fallback=fallback,
        )
        return data, meta

    def vivado_source(
        self,
        file_path: str,
        *,
        xpr_path: str = "",
        line: int = 0,
        label: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        data = read_source_view(
            file_path,
            xpr_path=xpr_path,
            line=line,
            label=label,
            settings=self.settings,
        )
        meta = self._meta(
            provider="offline",
            model="vivado-source-view",
            started=started,
            warnings=warnings,
            fallback=fallback,
        )
        return data, meta

    def vivado_context(
        self,
        xpr_path: str,
        query: str = "",
        log_path: str = "",
        max_chars: int = 6000,
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        from .vivado.retrieval import build_candidates

        signature = report_signature(xpr_path, log_path, self.settings)
        cached = self._vivado_context_cache.get(signature)
        report_cache_hit = cached is not None
        analysis_ms = 0
        if cached is not None:
            report, candidates = cached
        else:
            analysis_started = time.perf_counter()
            report = analyze_vivado_project(
                xpr_path,
                log_path,
                run_tool=False,
                run_reports=False,
                settings=self.settings,
            )
            candidates = build_candidates(report)
            analysis_ms = max(0, int((time.perf_counter() - analysis_started) * 1000))
            self._vivado_context_cache[signature] = (report, candidates)
            if len(self._vivado_context_cache) > 16:
                self._vivado_context_cache.pop(next(iter(self._vivado_context_cache)))
        data = build_context(
            report,
            query,
            max_chars=max_chars,
            embedding_ranker=self.embedding_ranker,
            reranker=self.vivado_reranker if self.settings.reranker_enabled else None,
            candidates=candidates,
        )
        retrieval = data.setdefault("retrieval", {})
        retrieval["cache_hit"] = report_cache_hit
        retrieval["analysis_cache_hit"] = report_cache_hit
        retrieval["candidate_cache_hit"] = report_cache_hit
        retrieval["analysis_ms"] = analysis_ms
        retrieval["ranking_ms"] = int(retrieval.get("latency_ms") or 0)
        data["project_index"] = {
            "module_count": len(report.get("modules", [])),
            "signal_count": sum(len(item.get("signals", [])) for item in report.get("modules", [])),
            "parameter_count": sum(len(item.get("parameters", [])) for item in report.get("modules", [])),
            "parse_error_modules": (report.get("project_index") or {}).get("parse_error_modules", []),
        }
        meta = self._meta(
            provider="offline",
            model="vivado-context-index",
            started=started,
            warnings=warnings,
            fallback=fallback,
        )
        return data, meta

    def vivado_bundle(
        self,
        xpr_path: str,
        bit_path: str,
        hex_path: str,
        *,
        hwh_path: str = "",
        xsa_path: str = "",
        confirm: bool = False,
        note: str = "",
    ) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        data, _ = create_ego1_bundle(
            xpr_path,
            bit_path,
            hex_path,
            hwh_path=hwh_path,
            xsa_path=xsa_path,
            confirm=confirm,
            note=note,
            settings=self.settings,
        )
        title = f"EGO1 打包：{data.get('manifest', {}).get('project', {}).get('name', 'Vivado 工程')}"
        if current_ui_language() == "en":
            data = localize_offline(data)
            title = translate_offline(title)
        data, meta = self._finish(
            action="vivado_bundle",
            language="verilog",
            title=title,
            data=data,
            provider="offline",
            model="ego1-bundle",
            started=started,
            warnings=warnings,
            fallback=fallback,
        )
        return data, meta

    def vivado_projects(self) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        data = {
            "projects": list_vivado_projects(self.settings),
            "roots": list(self.settings.vivado_project_roots),
            "vivado_home": self.settings.vivado_home,
            "run_enabled": bool(self.settings.vivado_run_enabled),
        }
        meta = self._meta(
            provider="offline",
            model="vivado-project-doctor",
            started=started,
            warnings=warnings,
            fallback=fallback,
        )
        return data, meta

    def workspace_load(
        self,
        files: list[dict],
        workspace_name: str = "",
        workspace_path: str = "",
    ) -> tuple[dict, dict]:
        """Load workspace files into a session without calling the model or adding history."""
        started = time.perf_counter()
        warnings: list[str] = []
        data = analyze_workspace(files)
        data["workspace_name"] = str(workspace_name or "").strip()[:200]
        data["workspace_path"] = str(workspace_path or "").strip()[:2000]
        note = "工作区已自动载入；当前只运行了本地静态检查，点击“检查项目”可进行模型检查。"
        data["notes"] = (str(data.get("notes") or "") + " " + note).strip()
        meta = self._meta("offline", "workspace-loader", started, warnings, False)
        session_id = self.workspace_sessions.put(data, meta)
        response = localize_workspace_data(data, current_ui_language())
        response["session_id"] = session_id
        return response, meta

    def workspace_session(self, session_id: str) -> tuple[dict, dict] | None:
        stored = self.workspace_sessions.get(session_id)
        if not stored:
            return None
        data, meta = stored
        data = dict(data)
        data["session_id"] = session_id
        return localize_workspace_data(data, current_ui_language()), meta

    # ------------------------------------------------------------------
    # Health, history
    # ------------------------------------------------------------------
    def llm_metrics(self, days: int = 7) -> tuple[dict, dict]:
        started = time.perf_counter()
        data = self.store.llm_usage_summary(days)
        try:
            data["today"] = self.store.llm_usage_today()
        except Exception:
            data["today"] = {}
        data["limits"] = {
            "daily_token_limit": self.settings.llm_daily_token_limit,
            "daily_cost_limit": self.settings.llm_daily_cost_limit,
            "rate_limit_per_minute": self.settings.llm_rate_limit_per_minute,
            "price_map_configured": bool(self.settings.llm_price_map),
            "price_currency": "user-defined (per million tokens)",
        }
        meta = self._meta("offline", "llm-metrics", started, [], False)
        return data, meta

    def health(self) -> tuple[dict, dict]:
        started = time.perf_counter()
        warnings: list[str] = []
        fallback = self._initial_fallback(warnings)
        provider = self.settings.active_provider
        model = (
            self.settings.llm_model if provider == "llm" else OFFLINE_MODEL
        )
        # Refresh the cached Ollama probe so the status bar does not stay
        # "FIM unavailable" after a backend restart until the first completion.
        self.fim.available()
        data = {
            "name": self.settings.app_name,
            "version": self.settings.version,
            "provider": provider,
            "requested_provider": self.settings.provider_requested,
            "model": model,
            "llm_ready": self.settings.any_llm_ready,
            "note": self.settings.provider_note,
            "routes": [
                self.settings.public_route(task)
                for task in sorted(self.settings.llm_routes)
            ],
            "providers": self.settings.provider_catalog(),
            "permissions": PRODUCT_PERMISSIONS,
            "languages": [
                "Python",
                "Java",
                "JavaScript",
                "C++",
            ],
            "features": [
                "自然语言生成代码",
                "多语言支持",
                "智能补全",
                "FIM 本地补全（Qwen2.5-Coder / Ollama）",
                "ruff / Node 静态检查",
                "代码审查",
                "代码解释",
                "单元测试生成",
                "API 文档生成",
                "错误诊断",
                "多文件项目检查",
                "光标符号上下文",
                "Vivado 工程诊断",
                "keryx CLI",
                "历史记录",
                "VS Code / IntelliJ 集成",
            ],
            "history_limit": 20,
            "fim": self.fim.info(),
            "static_tools": tool_status(),
        }
        return data, self._meta(provider, model, started, warnings, fallback)

    def history(self, limit: int = 20) -> tuple[dict, dict]:
        started = time.perf_counter()
        provider = self.settings.active_provider
        model = self.settings.llm_model if provider == "llm" else OFFLINE_MODEL
        return {"items": self.store.list(limit)}, self._meta(
            provider, model, started, [], False
        )

    def clear_history(self) -> tuple[dict, dict]:
        started = time.perf_counter()
        removed = self.store.clear()
        provider = self.settings.active_provider
        model = self.settings.llm_model if provider == "llm" else OFFLINE_MODEL
        return {"removed": removed}, self._meta(provider, model, started, [], False)
