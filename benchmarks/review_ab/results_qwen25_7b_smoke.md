# Keryx review A/B 结果

- 时间：2026-12-26T04:32:19.075591+00:00
- 样例数：2
- 说明：真实模型调用；费用仅在提供单价时估算。

| 臂 | 主路由 | 缺陷命中（全部问题） | 缺陷命中（LLM 新增） | JSON 可用 | 回退率 | 平均延迟 | p95 延迟 | 输入 tokens | 输出 tokens | 估算费用 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | ollama/qwen2.5-coder:7b, deepseek/deepseek-chat | 2/2 (1.0) | 2/2 (1.0) | 2/2 | 1.0 | 64768.0 ms | 64035 ms | 2081 | 1716 | 0.008945 |
| B | deepseek/deepseek-chat | 2/2 (1.0) | 1/2 (0.5) | 2/2 | 0.0 | 4813.5 ms | 4101 ms | 2081 | 1249 | 0.007077 |

## 臂 A 逐例结果

| 样例 | 语言 | 命中全部 | 命中 LLM | LLM 问题数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| py-mutable-default | python | True | True | 4 | deepseek/deepseek-flash | True | 65501 |
| py-off-by-one | python | True | True | 3 | deepseek/deepseek-flash | True | 64035 |

## 臂 B 逐例结果

| 样例 | 语言 | 命中全部 | 命中 LLM | LLM 问题数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| py-mutable-default | python | True | False | 3 | deepseek/deepseek-flash | False | 4101 |
| py-off-by-one | python | True | True | 2 | deepseek/deepseek-flash | False | 5526 |

