#!/usr/bin/env python3
"""A/B harness for the diagnose task route.

It runs the same known-error cases through two diagnose routes and records
root-cause hits, JSON stability, latency, token usage/cost and fallback rate.
Credentials come from the normal Keryx environment/.env configuration; the
script never prints API keys.

Examples
--------
Show the plan without calling a model:

    .venv/bin/python scripts/diagnose_ab.py \
      --a '{"provider":"deepseek","model":"deepseek-v4-pro"}' --dry-run

Run the A/B (paid API calls; requires --confirm-paid):

    .venv/bin/python scripts/diagnose_ab.py \
      --a '{"provider":"deepseek","model":"deepseek-v4-pro","fallbacks":[{"provider":"deepseek","model":"deepseek-chat"}]}' \
      --a-price-input 4.5 --a-price-output 13.5 \
      --confirm-paid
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

DEFAULT_CASES = ROOT / "benchmarks" / "diagnose_ab" / "cases.json"
DEFAULT_OUT = ROOT / "benchmarks" / "diagnose_ab" / "results.json"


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
        if not {"id", "language", "error", "expected"} <= set(case):
            raise SystemExit(f"样例缺少必要字段：{case.get('id')}")
        if not case.get("code") and not case.get("code_files"):
            raise SystemExit(f"样例缺少代码：{case.get('id')}")
    return cases


def resolve_code(case: dict) -> str:
    if case.get("code"):
        return str(case["code"])
    root = ROOT / str(case.get("code_root") or "")
    parts = []
    for rel in case.get("code_files") or []:
        path = root / str(rel)
        parts.append(f"# file: {rel}\n{path.read_text(encoding='utf-8')}")
    return "\n\n".join(parts)


def matches(text: str, expected: list[str]) -> bool:
    lowered = (text or "").lower()
    return any(str(keyword).lower() in lowered for keyword in expected)


def task_targets(settings: Settings) -> list[dict]:
    chain = settings.route_chain("diagnose")
    return [
        {
            "provider_id": route.get("provider_id") or route.get("provider") or "",
            "model": route.get("model") or "",
            "base_url": route.get("base_url") or "",
        }
        for route in chain
    ]


def prepare_arm(route: dict | None, database_dir: Path, name: str) -> tuple[Settings, KeryxService]:
    routes = {"diagnose": route} if route else {}
    settings = dataclasses.replace(
        env_settings,
        provider_requested="llm",
        llm_routes=routes,
        database_path=database_dir / f"{name}.db",
    )
    return settings, KeryxService(settings, HistoryStore(settings.database_path))


def run_case(service: KeryxService, case: dict) -> dict:
    try:
        data, meta = service.diagnose(
            case["error"], resolve_code(case), case["language"]
        )
    except Exception as exc:  # noqa: BLE001 - record any harness failure
        return {
            "id": case["id"],
            "error": f"{type(exc).__name__}: {exc}",
            "hit": False,
        }

    causes = data.get("likely_causes") or []
    paths = data.get("error_path") or []
    text = "\n".join(
        [
            str(data.get("summary") or ""),
            *[
                f"{item.get('cause', '')} {item.get('explanation', '')}"
                for item in causes
                if isinstance(item, dict)
            ],
            *[
                f"{item.get('title', '')} {item.get('detail', '')} {item.get('evidence', '')}"
                for item in paths
                if isinstance(item, dict)
            ],
            *[str(item) for item in data.get("fixes") or []],
            str(data.get("beginner_tip") or ""),
            *[str(item) for item in data.get("verification") or []],
        ]
    )
    attempts = list(meta.get("attempts") or [])
    return {
        "id": case["id"],
        "source": case.get("source", ""),
        "language": case["language"],
        "hit": matches(text, case["expected"]),
        "cause_count": len(causes),
        "summary": str(data.get("summary") or "")[:600],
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

    hits = sum(1 for result in parsed if result.get("hit"))
    json_ok = sum(1 for result in parsed if result.get("provider") == "llm")
    fallback_cases = sum(1 for result in parsed if result.get("fallback_used"))
    return {
        "cases": total,
        "errors": total - len(parsed),
        "hit": hits,
        "hit_rate": round(hits / total, 4) if total else 0.0,
        "final_json_ok": json_ok,
        "final_json_ok_rate": round(json_ok / total, 4) if total else 0.0,
        "fallback_cases": fallback_cases,
        "fallback_rate": round(fallback_cases / total, 4) if total else 0.0,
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
        "# Keryx diagnose A/B 结果",
        "",
        f"- 时间：{payload['created_at']}",
        f"- 样例数：{payload['case_count']}",
        "- 说明：真实模型调用；费用仅在提供单价时估算。",
        "",
        "| 臂 | 主路由 | 根因命中 | JSON 可用 | 回退率 | 平均延迟 | p95 延迟 | 输入 tokens | 输出 tokens | 估算费用 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name in ("a", "b"):
        arm = payload["arms"][name]
        agg = arm["aggregate"]
        targets = ", ".join(
            f"{item['provider_id']}/{item['model']}" for item in arm["targets"]
        )
        lines.append(
            "| {name} | {targets} | {hit}/{total} ({rate}) | {json_ok}/{total} | "
            "{fallback_rate} | {avg} ms | {p95} ms | {pin} | {pout} | {cost} |".format(
                name=name.upper(),
                targets=targets,
                hit=agg["hit"],
                total=agg["cases"],
                rate=agg["hit_rate"],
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
        lines.append("| 样例 | 来源 | 命中 | 原因数 | 最终 provider | 回退 | 延迟 ms |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for item in arm["results"]:
            lines.append(
                f"| {item.get('id')} | {item.get('source')} | {item.get('hit')} | "
                f"{item.get('cause_count')} | {item.get('provider_id')}/{item.get('model')} | "
                f"{item.get('fallback_used')} | {item.get('elapsed_ms')} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Keryx diagnose route A/B harness")
    parser.add_argument("--a", required=True, help="A 臂 diagnose 路由 JSON（专业模型）")
    parser.add_argument("--b", default=None, help="B 臂 diagnose 路由 JSON；省略则使用默认底座")
    parser.add_argument("--cases", default=str(DEFAULT_CASES))
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--markdown", default="")
    parser.add_argument("--a-price-input", type=float, default=None)
    parser.add_argument("--a-price-output", type=float, default=None)
    parser.add_argument("--b-price-input", type=float, default=None)
    parser.add_argument("--b-price-output", type=float, default=None)
    parser.add_argument("--price-map", default="")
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

    probe_dir = Path(tempfile.mkdtemp(prefix="keryx-diagnose-ab-"))
    settings_a, service_a = prepare_arm(route_a, probe_dir, "a")
    settings_b, service_b = prepare_arm(route_b, probe_dir, "b")
    targets_a = task_targets(settings_a)
    targets_b = task_targets(settings_b)

    print("diagnose A/B 计划")
    print(f"  样例：{len(cases)} 个，共 {len(cases) * 2} 次 diagnose 调用")
    print("  A 臂目标：" + " -> ".join(f"{t['provider_id']}/{t['model']}" for t in targets_a))
    print("  B 臂目标：" + " -> ".join(f"{t['provider_id']}/{t['model']}" for t in targets_b))
    if targets_a and targets_b and targets_a[0] == targets_b[0] and not args.allow_same:
        print("A/B 的主路由相同；如确实要比较同模型，请加 --allow-same。", file=sys.stderr)
        return 2
    if not args.dry_run:
        for label, settings in (("A", settings_a), ("B", settings_b)):
            primary = settings.route_chain("diagnose")[0]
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

    results_a = [run_case(service_a, case) for case in cases]
    results_b = [run_case(service_b, case) for case in cases]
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
            f"{name.upper()}: 根因命中 {agg['hit']}/{agg['cases']}，"
            f"JSON 可用 {agg['final_json_ok']}/{agg['cases']}，"
            f"回退率 {agg['fallback_rate']}，"
            f"平均延迟 {agg['avg_latency_ms']} ms，"
            f"费用 {agg['estimated_cost']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
