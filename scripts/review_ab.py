#!/usr/bin/env python3
"""A/B harness for the review task route.

It runs the same 10 known-defect cases through two review routes and records
defect hits, JSON stability, latency, token usage/cost and fallback rate.  It
never reads or prints API keys; provider credentials come from the normal
Keryx environment/.env configuration.

Examples
--------
Show the plan without calling a model:

    .venv/bin/python scripts/review_ab.py \
      --a '{"provider":"deepseek","model":"deepseek-v4-pro"}' --dry-run

Run the A/B (paid API calls; requires --confirm-paid):

    .venv/bin/python scripts/review_ab.py \
      --a '{"provider":"deepseek","model":"deepseek-v4-pro","fallbacks":[{"provider":"deepseek","model":"deepseek-chat"}]}' \
      --a-price-input 4.5 --a-price-output 13.5 \
      --confirm-paid

For a local primary (zero marginal cost) with a cloud fallback, use
``--price-map`` so only cloud attempts are priced, for example
``--price-map '{"ollama":{"input":0,"output":0},"deepseek":{"input":1.0,"output":4.0}}'``.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings, settings as env_settings  # noqa: E402
from app.db import HistoryStore  # noqa: E402
from app.service import KeryxService  # noqa: E402

DEFAULT_CASES = ROOT / "benchmarks" / "review_ab" / "cases.json"
DEFAULT_OUT = ROOT / "benchmarks" / "review_ab" / "results.json"


def parse_route(raw: str | None, flag: str) -> dict | None:
    if raw is None:
        return None
    text = raw.strip()
    if text.startswith("@"):
        text = Path(text[1:]).read_text(encoding="utf-8")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{flag} 不是合法 JSON：{exc}") from exc
    if not isinstance(value, dict):
        raise SystemExit(f"{flag} 必须是 JSON 对象。")
    return value


def load_cases(path: Path) -> list[dict]:
    cases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise SystemExit(f"样例文件为空或格式不正确：{path}")
    for case in cases:
        if not {"id", "language", "code", "expected"} <= set(case):
            raise SystemExit(f"样例缺少必要字段：{case.get('id')}")
    return cases


def issue_text(issues: list[dict]) -> str:
    return "\n".join(
        f"{issue.get('title', '')} {issue.get('message', '')} {issue.get('suggestion', '')}"
        for issue in issues
    ).lower()


def matches(text: str, expected: list[str]) -> bool:
    return any(str(keyword).lower() in text for keyword in expected)


def task_targets(settings: Settings) -> list[dict]:
    chain = settings.route_chain("review")
    return [
        {
            "provider_id": route.get("provider_id") or route.get("provider") or "",
            "model": route.get("model") or "",
            "base_url": route.get("base_url") or "",
        }
        for route in chain
    ]


def prepare_arm(route: dict | None, database_dir: Path, name: str) -> tuple[Settings, KeryxService]:
    routes = {"review": route} if route else {}
    settings = dataclasses.replace(
        env_settings,
        provider_requested="llm",
        llm_routes=routes,
        database_path=database_dir / f"{name}.db",
    )
    return settings, KeryxService(settings, HistoryStore(settings.database_path))


def run_case(service: KeryxService, case: dict) -> dict:
    try:
        data, meta = service.review(case["code"], case["language"])
    except Exception as exc:  # noqa: BLE001 - record any harness failure
        return {
            "id": case["id"],
            "error": f"{type(exc).__name__}: {exc}",
            "hit_all": False,
            "hit_llm": False,
        }

    all_issues = list(data.get("issues") or [])
    llm_issues = [issue for issue in all_issues if issue.get("source") == "llm"]
    attempts = list(meta.get("attempts") or [])
    return {
        "id": case["id"],
        "title": case.get("title", ""),
        "language": case["language"],
        "hit_all": matches(issue_text(all_issues), case["expected"]),
        "hit_llm": matches(issue_text(llm_issues), case["expected"]),
        "llm_issue_count": len(llm_issues),
        "issue_titles": [issue.get("title", "") for issue in all_issues][:8],
        "provider": meta.get("provider"),
        "provider_id": meta.get("provider_id"),
        "model": meta.get("model"),
        "fallback": bool(meta.get("fallback")),
        "fallback_used": bool(meta.get("fallback_used")),
        "attempts": attempts,
        "elapsed_ms": meta.get("elapsed_ms"),
        "warnings": meta.get("warnings") or [],
        "prompt_tokens": sum(int(item.get("prompt_tokens") or 0) for item in attempts),
        "completion_tokens": sum(
            int(item.get("completion_tokens") or 0) for item in attempts
        ),
    }


def aggregate(
    results: list[dict],
    price_input: float | None,
    price_output: float | None,
    price_map: dict | None = None,
) -> dict:
    total = len(results)
    errors = [result for result in results if result.get("error")]
    parsed = [result for result in results if not result.get("error")]
    latencies = sorted(
        int(result["elapsed_ms"])
        for result in parsed
        if isinstance(result.get("elapsed_ms"), int)
    )
    prompt_tokens = sum(int(result.get("prompt_tokens") or 0) for result in parsed)
    completion_tokens = sum(
        int(result.get("completion_tokens") or 0) for result in parsed
    )
    failure_kinds: dict[str, int] = {}
    for result in parsed:
        for attempt in result.get("attempts") or []:
            kind = str(attempt.get("kind") or "")
            if kind:
                failure_kinds[kind] = failure_kinds.get(kind, 0) + 1

    cost = None
    if price_map:
        # Price every successful attempt by its provider.  A local provider can
        # be given {input: 0, output: 0}; a cloud fallback is then priced only
        # when it is actually called.
        cost = 0.0
        for result in parsed:
            for attempt in result.get("attempts") or []:
                prices = price_map.get(str(attempt.get("provider") or "")) or {}
                item_input = prices.get("input")
                item_output = prices.get("output")
                if item_input is None or item_output is None:
                    continue
                cost += (
                    int(attempt.get("prompt_tokens") or 0)
                    / 1_000_000
                    * float(item_input)
                    + int(attempt.get("completion_tokens") or 0)
                    / 1_000_000
                    * float(item_output)
                )
        cost = round(cost, 6)
    elif price_input is not None and price_output is not None:
        cost = round(
            prompt_tokens / 1_000_000 * price_input
            + completion_tokens / 1_000_000 * price_output,
            6,
        )
    return {
        "cases": total,
        "errors": len(errors),
        "hit_all": sum(1 for result in parsed if result.get("hit_all")),
        "hit_all_rate": round(
            sum(1 for result in parsed if result.get("hit_all")) / total, 4
        )
        if total
        else 0.0,
        "hit_llm": sum(1 for result in parsed if result.get("hit_llm")),
        "hit_llm_rate": round(
            sum(1 for result in parsed if result.get("hit_llm")) / total, 4
        )
        if total
        else 0.0,
        "final_json_ok": sum(1 for result in parsed if result.get("provider") == "llm"),
        "final_json_ok_rate": round(
            sum(1 for result in parsed if result.get("provider") == "llm") / total, 4
        )
        if total
        else 0.0,
        "fallback_cases": sum(
            1 for result in parsed if result.get("fallback_used")
        ),
        "fallback_rate": round(
            sum(1 for result in parsed if result.get("fallback_used")) / total, 4
        )
        if total
        else 0.0,
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "p95_latency_ms": (
            latencies[max(0, int(len(latencies) * 0.95) - 1)] if latencies else None
        ),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "estimated_cost": cost,
        "attempt_failure_kinds": failure_kinds,
    }


def markdown_summary(payload: dict) -> str:
    lines = [
        "# Keryx review A/B 结果",
        "",
        f"- 时间：{payload['created_at']}",
        f"- 样例数：{payload['case_count']}",
        "- 说明：真实模型调用；费用仅在提供单价时估算。",
        "",
        "| 臂 | 主路由 | 缺陷命中（全部问题） | 缺陷命中（LLM 新增） | JSON 可用 | 回退率 | 平均延迟 | p95 延迟 | 输入 tokens | 输出 tokens | 估算费用 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name in ("a", "b"):
        arm = payload["arms"][name]
        agg = arm["aggregate"]
        targets = ", ".join(
            f"{item['provider_id']}/{item['model']}" for item in arm["targets"]
        )
        lines.append(
            "| {name} | {targets} | {hit_all}/{total} ({hit_all_rate}) | "
            "{hit_llm}/{total} ({hit_llm_rate}) | {json_ok}/{total} | "
            "{fallback_rate} | {avg} ms | {p95} ms | {pin} | {pout} | {cost} |".format(
                name=name.upper(),
                targets=targets,
                hit_all=agg["hit_all"],
                total=agg["cases"],
                hit_all_rate=agg["hit_all_rate"],
                hit_llm=agg["hit_llm"],
                hit_llm_rate=agg["hit_llm_rate"],
                json_ok=agg["final_json_ok"],
                fallback_rate=agg["fallback_rate"],
                avg=agg["avg_latency_ms"],
                p95=agg["p95_latency_ms"],
                pin=agg["prompt_tokens"],
                pout=agg["completion_tokens"],
                cost=agg["estimated_cost"],
            )
        )
    lines.append("")
    for name in ("a", "b"):
        arm = payload["arms"][name]
        lines.append(f"## 臂 {name.upper()} 逐例结果")
        lines.append("")
        lines.append("| 样例 | 语言 | 命中全部 | 命中 LLM | LLM 问题数 | 最终 provider | 回退 | 延迟 ms |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for item in arm["results"]:
            lines.append(
                f"| {item.get('id')} | {item.get('language')} | {item.get('hit_all')} | "
                f"{item.get('hit_llm')} | {item.get('llm_issue_count')} | "
                f"{item.get('provider_id')}/{item.get('model')} | "
                f"{item.get('fallback_used')} | {item.get('elapsed_ms')} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Keryx review route A/B harness")
    parser.add_argument("--a", required=True, help="A 臂 review 路由 JSON（专业模型）")
    parser.add_argument("--b", default=None, help="B 臂 review 路由 JSON；省略则使用默认底座")
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--markdown", default="")
    parser.add_argument("--a-price-input", type=float, default=None)
    parser.add_argument("--a-price-output", type=float, default=None)
    parser.add_argument("--b-price-input", type=float, default=None)
    parser.add_argument("--b-price-output", type=float, default=None)
    parser.add_argument(
        "--price-map",
        default="",
        help='按 provider 计价 JSON，例如 {"ollama":{"input":0,"output":0},"deepseek":{"input":1.0,"output":4.0}}',
    )
    parser.add_argument("--allow-same", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--confirm-paid",
        action="store_true",
        help="确认本次会发起真实、可能计费的模型调用",
    )
    args = parser.parse_args(argv)

    route_a = parse_route(args.a, "--a")
    route_b = parse_route(args.b, "--b")
    price_map = parse_route(args.price_map, "--price-map") if args.price_map else None
    cases = load_cases(Path(args.cases))
    if args.limit > 0:
        cases = cases[: args.limit]

    probe_dir = Path(tempfile.mkdtemp(prefix="keryx-review-ab-"))
    settings_a, _service_a = prepare_arm(route_a, probe_dir, "a")
    settings_b, _service_b = prepare_arm(route_b, probe_dir, "b")
    targets_a = task_targets(settings_a)
    targets_b = task_targets(settings_b)

    print("review A/B 计划")
    print(f"  样例：{len(cases)} 个，共 {len(cases) * 2} 次 review 调用")
    print("  A 臂目标：" + " -> ".join(f"{t['provider_id']}/{t['model']}" for t in targets_a))
    print("  B 臂目标：" + " -> ".join(f"{t['provider_id']}/{t['model']}" for t in targets_b))
    if targets_a and targets_b and targets_a[0] == targets_b[0] and not args.allow_same:
        print("A/B 的主路由相同；如确实要比较同模型，请加 --allow-same。", file=sys.stderr)
        return 2
    if not args.dry_run:
        for label, settings in (("A", settings_a), ("B", settings_b)):
            primary = settings.route_chain("review")[0]
            if not str(primary.get("api_key") or "").strip():
                print(f"{label} 臂主路由未配置 Key，无法进行真实调用。", file=sys.stderr)
                return 2
        if not args.confirm_paid:
            print(
                "真实模型调用可能产生费用。确认后请加 --confirm-paid 重新运行。",
                file=sys.stderr,
            )
            return 2

    if args.dry_run:
        print("dry-run：未发起任何模型调用。")
        return 0

    results_a = [run_case(_service_a, case) for case in cases]
    results_b = [run_case(_service_b, case) for case in cases]
    # The probes above already have history stores; reuse the services built
    # above for the real run.  A separate history file per arm avoids mixing
    # two routes in the metrics table.
    payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "case_count": len(cases),
        "price_map": price_map,
        "arms": {
            "a": {
                "route": route_a,
                "targets": targets_a,
                "price_input": args.a_price_input,
                "price_output": args.a_price_output,
                "results": results_a,
                "aggregate": aggregate(
                    results_a, args.a_price_input, args.a_price_output, price_map
                ),
            },
            "b": {
                "route": route_b,
                "targets": targets_b,
                "price_input": args.b_price_input,
                "price_output": args.b_price_output,
                "results": results_b,
                "aggregate": aggregate(
                    results_b, args.b_price_input, args.b_price_output, price_map
                ),
            },
        },
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"结果已写入：{out_path}")
    summary = markdown_summary(payload)
    md_path = Path(args.markdown) if args.markdown else out_path.with_suffix(".md")
    md_path.write_text(summary, encoding="utf-8")
    print(f"摘要已写入：{md_path}")
    for name in ("a", "b"):
        agg = payload["arms"][name]["aggregate"]
        print(
            f"{name.upper()}: 命中全部 {agg['hit_all']}/{agg['cases']}，"
            f"命中 LLM {agg['hit_llm']}/{agg['cases']}，"
            f"JSON 可用 {agg['final_json_ok']}/{agg['cases']}，"
            f"回退率 {agg['fallback_rate']}，"
            f"平均延迟 {agg['avg_latency_ms']} ms，"
            f"费用 {agg['estimated_cost']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
