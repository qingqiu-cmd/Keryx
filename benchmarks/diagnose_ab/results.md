# Keryx diagnose A/B 结果

- 时间：2026-12-26T05:09:20.106043+00:00
- 样例数：10
- 说明：真实模型调用；费用仅在提供单价时估算。

| 臂 | 主路由 | 根因命中 | JSON 可用 | 回退率 | 平均延迟 | p95 延迟 | 输入 tokens | 输出 tokens | 估算费用 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | deepseek/deepseek-v4-pro, deepseek/deepseek-chat | 10/10 (1.0) | 10/10 | 1.0 | 35591.3 ms | 38127 ms | 15011 | 11178 | 0.218452 |
| B | deepseek/deepseek-chat | 10/10 (1.0) | 10/10 | 0.0 | 4348.8 ms | 5640 ms | 15011 | 10037 | 0.055159 |

## 臂 A 逐例结果

| 样例 | 来源 | 命中 | 原因数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- |
| club-attendance-zero-capacity | club_manager | True | 2 | deepseek/deepseek-flash | True | 35783 |
| club-remove-cancelled-keyerror | club_manager | True | 2 | deepseek/deepseek-flash | True | 33523 |
| club-member-since-days-attribute | club_manager | True | 2 | deepseek/deepseek-flash | True | 34298 |
| club-build-tree-recursion | club_manager | True | 2 | deepseek/deepseek-flash | True | 38721 |
| club-register-missing-event | club_manager | True | 3 | deepseek/deepseek-flash | True | 33592 |
| club-report-empty-members | club_manager | True | 2 | deepseek/deepseek-flash | True | 33029 |
| club-average-empty | club_manager | True | 2 | deepseek/deepseek-flash | True | 35064 |
| club-malformed-events-none | club_manager | True | 2 | deepseek/deepseek-flash | True | 38079 |
| study-demo-date-vs-str | traceback_locate | True | 2 | deepseek/deepseek-flash | True | 35697 |
| study-demo-missing-due-date | traceback_locate | True | 3 | deepseek/deepseek-flash | True | 38127 |

## 臂 B 逐例结果

| 样例 | 来源 | 命中 | 原因数 | 最终 provider | 回退 | 延迟 ms |
| --- | --- | --- | --- | --- | --- | --- |
| club-attendance-zero-capacity | club_manager | True | 2 | deepseek/deepseek-flash | False | 5226 |
| club-remove-cancelled-keyerror | club_manager | True | 2 | deepseek/deepseek-flash | False | 5640 |
| club-member-since-days-attribute | club_manager | True | 2 | deepseek/deepseek-flash | False | 3427 |
| club-build-tree-recursion | club_manager | True | 2 | deepseek/deepseek-flash | False | 3889 |
| club-register-missing-event | club_manager | True | 2 | deepseek/deepseek-flash | False | 4255 |
| club-report-empty-members | club_manager | True | 2 | deepseek/deepseek-flash | False | 3014 |
| club-average-empty | club_manager | True | 2 | deepseek/deepseek-flash | False | 2879 |
| club-malformed-events-none | club_manager | True | 3 | deepseek/deepseek-flash | False | 4027 |
| study-demo-date-vs-str | traceback_locate | True | 3 | deepseek/deepseek-flash | False | 7013 |
| study-demo-missing-due-date | traceback_locate | True | 3 | deepseek/deepseek-flash | False | 4118 |

