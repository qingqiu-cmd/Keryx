# Keryx review A/B 样例

本目录用于评估 review 任务路由的质量、稳定性、延迟和费用。

- `cases.json`：10 个已知缺陷样例，覆盖 Python、JavaScript、C++；每个样例给出期望命中的关键词；
- `results.json` / `results.md`：真实运行结果（由 `scripts/review_ab.py` 生成）。

评测指标：

- 缺陷命中：分别统计“全部问题”（静态规则 + LLM）与“LLM 新增问题”；
- JSON 稳定性：最终 `meta.provider == "llm"` 的比例，以及尝试失败类型；
- 回退率：`meta.fallback_used` 为真的比例；
- 延迟：每次 review 的 `meta.elapsed_ms` 平均值与 p95；
- 费用：从 `meta.attempts` 汇总输入/输出 token，按传入的每百万 token 单价估算；未提供单价时只统计 token。

注意：关键词命中是小样本启发式评测，不能替代人工接受率；一次运行也不能代表长期成本或延迟。

## 2026-12-26 结果摘要

- A 臂 `deepseek/deepseek-v4-pro`（隐式回退 `deepseek-chat`）：全部命中 9/10，LLM 命中 9/10，
  JSON 可用 10/10，回退率 0.0，平均 40011.6 ms，估算费用 0.471087 元；
- B 臂默认 `deepseek-chat`（接口实际返回 `deepseek-flash`）：10/10、9/10、10/10、0.0、
  3455.6 ms、0.036924 元；
- 费用按 DeepSeek 官方价格页 2026-12-26 的空闲时段、缓存未命中输入价估算，未区分缓存命中，偏高。

### 本地 Qwen2.5-Coder 7B（300 秒超时）

- A 臂 `qwen2.5-coder:7b`：全部 10/10、LLM 9/10、JSON 10/10、回退 0、平均 123.9 秒、本地费用 0；
- B 臂默认：9/10、9/10、JSON 9/10（一次 JSON 解析失败）、平均 4.56 秒、0.037 元；
- 默认 60 秒超时下 A 臂 2/2 超时回退；单例本地抽查出现 summary 误报；
- 决定：保留 DeepSeek 默认。结果见 `results_qwen25_7b.md`。

### OpenRouter Qwen3-Coder Next

- A 臂 `qwen/qwen3-coder-next`：全部 10/10、LLM 10/10、JSON 10/10、回退 0、
  平均 13036.7 ms、估算 0.049625 元；
- B 臂默认 `deepseek-chat`：10/10、10/10、10/10、0.0、4717.4 ms、0.035736 元；
- 费用按 2026-12-24 汇率 1 USD≈6.6791 CNY 换算：Qwen 输入 $0.12/百万、输出 $0.80/百万；
  DeepSeek 输入 1 元/百万、输出 4 元/百万；未区分缓存命中；
- 结论：10 个样例上两者都达到 10/10 命中，Qwen 没有质量优势，延迟约 2.76 倍、估算费用约
  1.39 倍，因此保留 DeepSeek 默认，不扩展到 tests。结果见 `results_qwen3coder_next.md`。
- 注：OpenRouter 已配置（Key 在 `.env`，不提交），账户余额 $5；本轮 A 臂实际 OpenRouter
  费用约 $0.0074。

复现方式见 [`docs/模型接入.md`](../../docs/模型接入.md) 的 review A/B 小节。
