# Keryx review A/B 结果

- 时间：2026-12-26T04:57:03.930070+00:00
- 样例数：10
- 说明：真实模型调用；费用仅在提供单价时估算。

| 臂 | 主路由 | 缺陷命中（全部问题） | 缺陷命中（LLM 新增） | JSON 可用 | 回退率 | 平均延迟 | p95 延迟 | 输入 tokens | 输出 tokens | 估算费用 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | ollama/qwen2.5-coder:7b, deepseek/deepseek-chat | 10/10 (1.0) | 9/10 (0.9) | 10/10 | 0.0 | 123920.6 ms | 184079 ms | 9976 | 4136 | 0.0 |
| B | deepseek/deepseek-chat | 9/10 (0.9) | 9/10 (0.9) | 9/10 | 0.0 | 4555.9 ms | 5241 ms | 8921 | 7024 | 0.037017 |

## 臂 A 逐例结果

| 样例 | 语言 | 命中全部 | 命中 LLM | LLM 问题数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| py-mutable-default | python | True | False | 2 | ollama/qwen2.5-coder:7b | False | 79829 |
| py-off-by-one | python | True | True | 2 | ollama/qwen2.5-coder:7b | False | 63900 |
| py-bare-except | python | True | True | 5 | ollama/qwen2.5-coder:7b | False | 233245 |
| py-division-by-zero | python | True | True | 1 | ollama/qwen2.5-coder:7b | False | 68632 |
| py-none-dereference | python | True | True | 2 | ollama/qwen2.5-coder:7b | False | 81753 |
| js-missing-await | javascript | True | True | 6 | ollama/qwen2.5-coder:7b | False | 184079 |
| js-off-by-one | javascript | True | True | 5 | ollama/qwen2.5-coder:7b | False | 154475 |
| cpp-use-after-free | cpp | True | True | 2 | ollama/qwen2.5-coder:7b | False | 94025 |
| cpp-unsafe-strcpy | cpp | True | True | 5 | ollama/qwen2.5-coder:7b | False | 177804 |
| py-resource-leak | python | True | True | 2 | ollama/qwen2.5-coder:7b | False | 101464 |

## 臂 B 逐例结果

| 样例 | 语言 | 命中全部 | 命中 LLM | LLM 问题数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| py-mutable-default | python | True | True | 4 | deepseek/deepseek-flash | False | 4403 |
| py-off-by-one | python | True | True | 2 | deepseek/deepseek-flash | False | 3106 |
| py-bare-except | python | True | True | 3 | deepseek/deepseek-flash | False | 4326 |
| py-division-by-zero | python | True | True | 3 | deepseek/deepseek-flash | False | 3162 |
| py-none-dereference | python | True | True | 4 | deepseek/deepseek-flash | False | 4364 |
| js-missing-await | javascript | True | True | 6 | deepseek/deepseek-flash | False | 4747 |
| js-off-by-one | javascript | False | False | 0 | /deterministic-rules-v1 | False | 5241 |
| cpp-use-after-free | cpp | True | True | 2 | deepseek/deepseek-flash | False | 4631 |
| cpp-unsafe-strcpy | cpp | True | True | 5 | deepseek/deepseek-flash | False | 4245 |
| py-resource-leak | python | True | True | 3 | deepseek/deepseek-flash | False | 7334 |

