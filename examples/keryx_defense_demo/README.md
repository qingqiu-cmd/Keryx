# Keryx 审优答辩演示项目：退款服务

> 这是一个**教学演示项目**，故意保留了多种典型缺陷。不要把它当成生产代码。
> 现有正确工程和产品源码都不在这里修改。

## 结构

```text
src/
  models.py           Order 数据模型
  db.py               演示用内存数据库
  utils.py            金额解析与格式化
  refund_service.py   主要缺陷：退款逻辑（审查/解释/测试/诊断）
  refund_report.py    安全与资源问题：SQL 拼接、裸 except、未关闭资源
tests/
  test_refund_service.py
  test_refund_report.py
run_demo.py           触发 TypeError 的小脚本
```

## 运行测试

在项目根目录执行：

```bash
python -m pytest -q
```

建议先运行一次，观察哪些用例失败；再把这些失败和文件路径交给 Keryx。

## 触发诊断用的 TypeError

```bash
python run_demo.py --type-error
```

预期 traceback 从 `refund_service.py` 的金额比较开始，错误类型为：

```text
TypeError: '<=' not supported between instances of 'str' and 'int'
```

## 现场演示顺序

1. **Review**：打开 `src/refund_service.py`，选中 `refund_order`，调用 Keryx 审查。重点看“不可达代码、可变默认参数、幂等/边界、类型未校验”等。
2. **Explain**：选区保持为 `refund_order`，调用解释，说明期望语义与当前代码的偏差。
3. **Tests**：为 `refund_order` 生成测试，再与仓库已有测试对照；注意测试运行需要用户确认。
4. **Diagnose**：终端运行 `python run_demo.py --type-error`，把 traceback 交给 Keryx 诊断。
5. **Generate**：用自然语言要求“先校验金额和类型再累加，增加余额上限和幂等保护”，观察建议而非自动覆盖。
6. **Project check**：对整个目录运行项目检查，观察 `refund_report.py` 中 SQL 拼接、裸 except、资源关闭等跨文件证据。

## 已知缺陷清单（供答辩讲解）

- `order.refunded += amount` 发生在金额校验之前：负数也会先改变订单，再抛异常；
- `events.append` 和 `REFUND_LOG.append` 位于 `return` 之后，审计记录不可达；
- 未判断重复退款/幂等；
- 未限制退款总额不超过已支付金额，而是静默截断；
- `events=[]` 是可变的默认参数；
- `amount` 没有类型校验，字符串会在加法或比较时触发 `TypeError`；
- 状态与提交发生在金额校正之前，状态和金额可能不一致；
- `refund_report.py` 用 f-string 拼接 SQL；
- `refund_report.py` 中 `connection.close()` 在 `return` 后，实际不可达；
- 导出函数使用 `open()` 且没有 `with`；
- `safe_find_refunds` 使用裸 `except:`，会吞掉真实错误；
- `refund_report.py` 中 `format_money` 与 `find_refunds` 的跨文件契约是项目检查的观察对象。

## 期望结果

运行测试时，预期会看到以下失败（具体名称以 pytest 输出为准）：

- `test_negative_amount`：负数在抛出 `ValueError` 之前已经改变了 `order.refunded`；
- `test_refund_cannot_exceed_remaining_balance`：超额退款被静默截断，而不是报错；
- `test_refund_is_idempotent`：重复请求会重复累加；
- `test_text_amount_is_rejected_as_value_error`：字符串金额触发的是 `TypeError`，不是明确的参数错误。

这些失败本身就是演示材料：先让工具发现问题，再看 Keryx 怎样解释和给出修改建议。
