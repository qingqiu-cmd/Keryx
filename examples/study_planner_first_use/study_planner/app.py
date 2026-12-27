"""Command line interface for StudyPlanner."""

import traceback

from .reporting import overdue_tasks, weekly_report
from .service import TaskService


def print_tasks(tasks) -> None:
    if not tasks:
        print("（没有任务）")
        return
    for task in tasks:
        mark = "✓" if task.completed else " "
        print(
            f"[{mark}] {task.id}. {task.title} | 截止 {task.due_date} | "
            f"{task.priority} | {task.estimated_minutes} 分钟"
        )


def prompt_add(service: TaskService) -> None:
    title = input("标题: ").strip()
    due = input("截止日期(YYYY-MM-DD): ").strip()
    priority = input("优先级(low/medium/high，回车=medium): ").strip() or "medium"
    minutes = input("预计分钟(回车=30): ").strip() or "30"
    task = service.add_task(title, due, priority, minutes)
    print(f"已添加：{task.id}. {task.title}")


def prompt_id() -> str:
    return input("任务 ID: ").strip()


def _handle_choice(service: TaskService, choice: str) -> bool:
    """处理一次菜单选择。返回 True 表示应退出循环。"""
    if choice == "1":
        print_tasks(service.list_tasks())
    elif choice == "2":
        prompt_add(service)
    elif choice == "3":
        task = service.complete_task(prompt_id())
        print(f"已完成：{task.title}")
    elif choice == "4":
        service.delete_task(prompt_id())
        print("已删除。")
    elif choice == "5":
        print_tasks(overdue_tasks(service.list_tasks()))
    elif choice == "6":
        print(weekly_report(service.list_tasks()))
    elif choice == "7":
        keyword = input("关键词: ").strip()
        print_tasks(service.search(keyword))
    elif choice == "0":
        print("再见。")
        return True
    else:
        print("无效输入。")
    return False


def _print_menu() -> None:
    print("\n=== StudyPlanner ===")
    print("1. 查看任务")
    print("2. 添加任务")
    print("3. 完成一个任务")
    print("4. 删除一个任务")
    print("5. 查看逾期任务")
    print("6. 本周学习计划")
    print("7. 搜索任务")
    print("0. 退出")


def main() -> None:
    service = TaskService()
    while True:
        _print_menu()
        choice = input("请选择: ").strip()
        try:
            if _handle_choice(service, choice):
                break
        except KeyError as error:
            print(f"没有找到任务：{error}")
        except ValueError as error:
            print(f"输入有误：{error}")
        except Exception as error:
            traceback.print_exc()
        


if __name__ == "__main__":
    main()
