# 社团活动管理器（Club Manager）

一个初学者练习项目：用 Python 管理社团成员和活动，`web/` 里有一个简单的前端原型，
`native/` 里保留了以前写的 C++ 出勤导出工具。项目目前只使用 Python 标准库。

## 目录

- `club_manager/`：命令行程序、成员/活动/报告逻辑
- `web/`：前端原型（还没有接后端 API）
- `native/`：旧的 C++ 出勤导出工具
- `data/`：JSON 数据文件

## 运行

```bash
python -m club_manager.app
```

## 功能

- 查看和添加成员
- 查看和创建活动
- 计算活动出勤率
- 查看成员统计
- 导出成员 CSV（`reports.py` 中提供函数，本版本暂未接菜单）

## 说明

这是学习项目，还没有数据库、权限系统和自动化测试；JSON 文件直接读写。
`web/index.html` 目前是静态原型，API 尚未实现。
