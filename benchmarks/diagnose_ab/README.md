# Keryx diagnose A/B 样例

本目录用于评估 diagnose 任务路由的根因定位质量、稳定性、延迟和费用。

- `cases.json`：10 个错误样例；
  - 8 个来自 `tests/error_corpus/club_manager` 的真实错误（只读调用，不修改演示项目）；
  - 2 个来自已有 traceback 定位样例（`study_demo` 的 date/str 比较和缺少 `due_date` 属性）。
- `results.json` / `results.md`：真实运行结果（由 `scripts/diagnose_ab.py` 生成）。

评测指标：

- 根因命中：在 `summary`、`likely_causes`、`error_path`、`fixes`、`beginner_tip`、`verification`
  中匹配样例期望关键词；
- JSON 稳定性：最终 `meta.provider == "llm"` 的比例，以及尝试失败类型；
- 回退率：`meta.fallback_used` 为真的比例；
- 延迟：每次 diagnose 的 `meta.elapsed_ms` 平均值与 p95；
- 费用：从 `meta.attempts` 汇总输入/输出 token，按传入的每百万 token 单价估算；未提供单价时只统计 token。

注意：关键词命中是小样本启发式评测，不能替代人工判断；club_manager 是故意保留错误的演示项目，
不要把样例当作产品代码修复。`tests/error_corpus` 的其余大规模生成语料不要在本目录的测试中整体打开。

复现方式见 [`docs/模型接入.md`](../../docs/模型接入.md) 的 diagnose A/B 小节。

## 2026-12-26 结果摘要

- A 臂 `deepseek/deepseek-v4-pro`（回退 `deepseek-chat`）：根因命中 10/10，JSON 10/10，
  回退率 1.0（9 次空内容 + 1 次 JSON 解析失败），平均 35.6 秒；最终全部由回退模型完成；
- B 臂默认 `deepseek/deepseek-chat`：根因 10/10，JSON 10/10，回退率 0，平均 4.35 秒，
  估算 0.055159 元；
- 当前 diagnose 的 `max_tokens=2400` 很可能被 v4-pro 的思考模式耗尽；A 臂报告的 0.218452 元
  费用不可靠（失败尝试没有 usage，回退 token 按 v4-pro 单价估算）；
- 结论：保留 DeepSeek 默认；公平比较 v4-pro 需提高该任务 `max_tokens` 或关闭思考模式后再跑并重新确认费用。

