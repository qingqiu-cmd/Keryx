# StudyPlanner 学习计划管理器（首次使用演练副本）

> 这是由 `examples/study_planner` 复制出来的首次使用演练副本，刻意保留了 4 个让现有测试失败的边界缺陷，以及若干可被 Keryx Review/Explain 发现的隐患。原 `examples/study_planner` 不被修改。请先观察失败，再按 Keryx 的解释手动改进；不要打开“自动修复”模式。

一个用于 Keryx 首次辅助演练的中型 Python 控制台项目：管理学习任务、截止日期、优先级和每周学习计划。

> 这是教学/演示项目，**故意保留了多个常见缺陷**，用于体验 Keryx 的首次诊断、修复、测试、审查和项目检查。不要用于生产。

## 功能

- 查看、添加、完成、删除学习任务
- 按关键词搜索任务
- 查看已逾期任务
- 生成每周学习时长报告
- 用 JSON 文件保存任务

## 运行

在项目根目录（`examples/study_planner`）执行：

```bash
python -m study_planner.app
```

Windows PowerShell：

```powershell
cd D:\TheSubmission\software_design\examples\study_planner
python -m study_planner.app
```

WSL：

```bash
cd /mnt/d/TheSubmission/software_design/examples/study_planner
python3 -m study_planner.app
```

## 测试

```bash
python -m unittest discover -s tests
```

## 报错时怎么定位文件

遇到意外错误时，程序会先打印：

```text
发生错误：TypeError: ...
```

随后会打印完整 **traceback**。从 traceback 中找最后一个属于本项目的 `File ".../study_planner/..."` 行，那才是出错的源码文件与行号；`File "<frozen runpy>"` 只是启动器，不是业务文件。

把这个 traceback、出错文件的路径和附近的函数/代码一起交给 Keryx。不要只贴最后一行 `NameError`，否则 Keryx 只能做离线规则匹配，无法准确定位。

如果某个程序（包括你自己的项目）用 `except Exception` 把 traceback 吞掉了，请先让它在异常时打印 `traceback.print_exc()`；否则任何诊断工具都无法从只有一句“发生错误”里知道文件位置。

## 数据

任务数据在 `data/tasks.json`。删除它不会自动重建（下一次启动会看到空任务列表）。
