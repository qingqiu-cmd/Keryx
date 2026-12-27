# Keryx review A/B 结果

- 时间：2026-12-26T05:55:32.065048+00:00
- 样例数：10
- 说明：真实模型调用；费用仅在提供单价时估算。

| 臂 | 主路由 | 缺陷命中（全部问题） | 缺陷命中（LLM 新增） | JSON 可用 | 回退率 | 平均延迟 | p95 延迟 | 输入 tokens | 输出 tokens | 估算费用 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | openrouter/qwen/qwen3-coder-next, deepseek/deepseek-chat | 10/10 (1.0) | 10/10 (1.0) | 10/10 | 0.0 | 13036.7 ms | 15605 ms | 9976 | 7791 | 0.049625 |
| B | deepseek/deepseek-chat | 10/10 (1.0) | 10/10 (1.0) | 10/10 | 0.0 | 4717.4 ms | 5965 ms | 9828 | 6477 | 0.035736 |

## 臂 A 逐例结果

| 样例 | 语言 | 命中全部 | 命中 LLM | LLM 问题数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| py-mutable-default | python | True | True | 4 | openrouter/qwen/qwen3-coder-next | False | 16515 |
| py-off-by-one | python | True | True | 4 | openrouter/qwen/qwen3-coder-next | False | 10586 |
| py-bare-except | python | True | True | 3 | openrouter/qwen/qwen3-coder-next | False | 11391 |
| py-division-by-zero | python | True | True | 4 | openrouter/qwen/qwen3-coder-next | False | 12989 |
| py-none-dereference | python | True | True | 5 | openrouter/qwen/qwen3-coder-next | False | 15564 |
| js-missing-await | javascript | True | True | 6 | openrouter/qwen/qwen3-coder-next | False | 15605 |
| js-off-by-one | javascript | True | True | 4 | openrouter/qwen/qwen3-coder-next | False | 13099 |
| cpp-use-after-free | cpp | True | True | 4 | openrouter/qwen/qwen3-coder-next | False | 11744 |
| cpp-unsafe-strcpy | cpp | True | True | 4 | openrouter/qwen/qwen3-coder-next | False | 11530 |
| py-resource-leak | python | True | True | 4 | openrouter/qwen/qwen3-coder-next | False | 11344 |

## 臂 B 逐例结果

| 样例 | 语言 | 命中全部 | 命中 LLM | LLM 问题数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| py-mutable-default | python | True | True | 3 | deepseek/deepseek-flash | False | 3397 |
| py-off-by-one | python | True | True | 2 | deepseek/deepseek-flash | False | 3193 |
| py-bare-except | python | True | True | 2 | deepseek/deepseek-flash | False | 4646 |
| py-division-by-zero | python | True | True | 3 | deepseek/deepseek-flash | False | 4480 |
| py-none-dereference | python | True | True | 4 | deepseek/deepseek-flash | False | 5382 |
| js-missing-await | javascript | True | True | 5 | deepseek/deepseek-flash | False | 5965 |
| js-off-by-one | javascript | True | True | 3 | deepseek/deepseek-flash | False | 5374 |
| cpp-use-after-free | cpp | True | True | 1 | deepseek/deepseek-flash | False | 3152 |
| cpp-unsafe-strcpy | cpp | True | True | 4 | deepseek/deepseek-flash | False | 6231 |
| py-resource-leak | python | True | True | 3 | deepseek/deepseek-flash | False | 5354 |

