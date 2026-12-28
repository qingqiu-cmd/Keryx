# Atlas Inventory Ops — Keryx 中大型项目检查 Demo

这是一个用于首次使用 Keryx 的中型偏大多语言演练项目：库存、订单、价格缓存、JSON 仓储、报表、Node 前端和少量 C++ 头文件。Python 业务只使用标准库，测试可以直接运行。

> **教学项目，故意保留缺陷。** 包含低级错误（裸 `except`、重复 import、资源泄漏、弱校验、可变默认参数）和高门槛问题（并发丢单、锁顺序、缓存键、幂等、税费计算、跨文件导入/依赖冲突）。请先跑测试和 Keryx，再修改源码；不要把这里的实现当成生产代码。

## 结构

```text
atlas/                 Python 业务模块
  models.py            数据模型
  validation.py        SKU/数量/日期/邮箱校验
  pricing.py           行金额、折扣、税
  cache.py             报价缓存
  repository.py        JSON 订单仓储
  inventory.py         库存锁定与转移
  orders.py            下单编排
  reporting.py         每周营收
  legacy.py            历史代码（故意有问题）
  cycle_a.py / cycle_b.py  循环导入
  legacy_import.py     缺失符号
tests/                 Python 测试（部分故意失败）
web/                   Node 前端（并发购物车测试）
native/                C++ 头文件/实现（项目检查用）
requirements.txt       运行依赖声明
requirements-dev.txt   开发依赖声明（含版本冲突）
pyproject.toml         Python 项目元数据
```

## 直接运行测试

在项目根目录执行：

```bash
python -m unittest discover -s tests -v
```

预期能复现几个失败用例。前端：

```bash
cd web
npm test
```

Node 18+ 即可；前端测试使用 `node:test`，不需要下载第三方包。

## 用 Keryx 检查

1. 在 VS Code 打开本文件夹；
2. 打开 Keryx 工作台，进入 **项目检查**；
3. 先看自动载入的 **本地静态** 结果，再在已连接模型时点击 **模型深度检查**；
4. 想看完整项目：在命令面板执行 **Keryx: 检查多个文件（跨文件）**，或打开 **Keryx: 在编辑器标签打开工作台** 后选择项目检查；
5. 单元测试不是 Keryx 项目检查按钮代跑的：先自行执行上面的 `python -m unittest` / `npm test`，再把失败输出和具体文件交给 Keryx 的 **生成当前代码测试**、**审查** 或 **错误诊断**。

## 初始基线（本次验证）

在当前 Keryx 2.12.5、DeepSeek 模型下运行：

- Python：13 个 unittest，**6 个失败**（校验、税费、缓存、周报表边界、幂等重试）；
- Node：1 个测试失败（并发购物车丢项）；
- Keryx 本地静态检查：**47 个问题**，其中 8 个跨文件、39 个单文件；
- Keryx 模型深度检查：**53 个问题**，其中 31 个 high；模型补充发现包括缓存键、锁顺序、幂等、周日期边界、依赖冲突和前端异步竞态。

这个基线用于确认工具确实在工作；修复后数字会下降，不要把它当固定答案。

## Keryx CLI 运行生成的测试（可选）

项目检查不代跑项目测试。若你用 Keryx 为单个文件生成了测试，并想让它在一个隔离临时目录执行，可使用 CLI（会要求确认，默认临时目录隔离、不修改源码）：

```bash
# 在仓库根目录，按需换成生成的测试路径
.venv/bin/keryx tests examples/keryx_atlas_demo/atlas/cache.py --requirement "缓存键必须包含 SKU、数量和折扣" -o /tmp/atlas_cache_test.py
.venv/bin/keryx run-tests --solution examples/keryx_atlas_demo/atlas/cache.py --test /tmp/atlas_cache_test.py --confirm
```

这仍不是“运行整个项目测试”：完整项目测试请使用项目自己的 `python -m unittest` / `npm test`。

## 建议的练习顺序

1. 先看测试失败，确认你能用 traceback 找到文件和行号；
2. 跑本地静态检查，处理像 `legacy.py` 这类低级问题；
3. 再点模型深度检查，重点核对并发、缓存、幂等、税费和跨文件依赖；
4. 修复后重新跑项目检查和项目自己的测试；
5. 每次只改一个根因，避免一次把多个问题混在一起。
