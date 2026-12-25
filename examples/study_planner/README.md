# StudyPlanner 学习计划管理器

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

## 数据

任务数据在 `data/tasks.json`。删除它不会自动重建（下一次启动会看到空任务列表）。
