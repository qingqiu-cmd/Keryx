# Keryx review A/B 结果

- 时间：2026-12-26T04:07:41.969952+00:00
- 样例数：10
- 说明：真实模型调用；费用仅在提供单价时估算。

| 臂 | 主路由 | 缺陷命中（全部问题） | 缺陷命中（LLM 新增） | JSON 可用 | 回退率 | 平均延迟 | p95 延迟 | 输入 tokens | 输出 tokens | 估算费用 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | deepseek/deepseek-v4-pro, deepseek/deepseek-chat | 9/10 (0.9) | 9/10 (0.9) | 10/10 | 0.0 | 40011.6 ms | 45538 ms | 10588 | 31366 | 0.471087 |
| B | deepseek/deepseek-chat | 10/10 (1.0) | 9/10 (0.9) | 10/10 | 0.0 | 3455.6 ms | 4061 ms | 9828 | 6774 | 0.036924 |

## 臂 A 逐例结果

| 样例 | 语言 | 命中全部 | 命中 LLM | LLM 问题数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| py-mutable-default | python | True | True | 4 | deepseek/deepseek-v4-pro | False | 45538 |
| py-off-by-one | python | True | True | 4 | deepseek/deepseek-v4-pro | False | 35981 |
| py-bare-except | python | True | True | 5 | deepseek/deepseek-v4-pro | False | 52751 |
| py-division-by-zero | python | True | True | 5 | deepseek/deepseek-v4-pro | False | 36103 |
| py-none-dereference | python | True | True | 5 | deepseek/deepseek-v4-pro | False | 32132 |
| js-missing-await | javascript | True | True | 6 | deepseek/deepseek-v4-pro | False | 44500 |
| js-off-by-one | javascript | True | True | 3 | deepseek/deepseek-v4-pro | False | 42260 |
| cpp-use-after-free | cpp | True | True | 2 | deepseek/deepseek-v4-pro | False | 38823 |
| cpp-unsafe-strcpy | cpp | True | True | 4 | deepseek/deepseek-v4-pro | False | 31181 |
| py-resource-leak | python | False | False | 5 | deepseek/deepseek-v4-pro | False | 40847 |

## 臂 B 逐例结果

| 样例 | 语言 | 命中全部 | 命中 LLM | LLM 问题数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| py-mutable-default | python | True | False | 3 | deepseek/deepseek-flash | False | 3432 |
| py-off-by-one | python | True | True | 3 | deepseek/deepseek-flash | False | 3336 |
| py-bare-except | python | True | True | 3 | deepseek/deepseek-flash | False | 3807 |
| py-division-by-zero | python | True | True | 2 | deepseek/deepseek-flash | False | 2751 |
| py-none-dereference | python | True | True | 3 | deepseek/deepseek-flash | False | 4061 |
| js-missing-await | javascript | True | True | 6 | deepseek/deepseek-flash | False | 4726 |
| js-off-by-one | javascript | True | True | 3 | deepseek/deepseek-flash | False | 2905 |
| cpp-use-after-free | cpp | True | True | 1 | deepseek/deepseek-flash | False | 2376 |
| cpp-unsafe-strcpy | cpp | True | True | 3 | deepseek/deepseek-flash | False | 3556 |
| py-resource-leak | python | True | True | 3 | deepseek/deepseek-flash | False | 3606 |

