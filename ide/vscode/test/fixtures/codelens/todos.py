def print_tasks(tasks):
    if not tasks:
        print("（没有任务）")
        return
    for task in tasks:
        mark = "✓" if task.completed else " "
        print(f"[{mark}] {task.id}. {task.title} | 截止 {task.due_date} | {task.priority} | {task.estimated_minutes} 分钟")
