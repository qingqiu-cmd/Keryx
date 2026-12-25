from __future__ import annotations

from . import events, members, reports
from .storage import load_events, load_members


def show_members():
    for member in load_members():
        status = "正常" if member["active"] else "停用"
        print(f"{member['id']}. {member['name']} <{member['email']}> {status}")


def add_member_flow():
    name = input("姓名: ")
    email = input("邮箱: ")
    roles = [role.strip() for role in input("角色(逗号分隔): ").split(",") if role.strip()]
    try:
        member = members.add_member(name, email, roles)
    except ValueError as exc:
        print(f"添加失败: {exc}")
        return
    print(f"已添加成员: {member['name']}")


def show_events():
    for event in load_events():
        print(f"{event['id']}. {event['title']} ({event['date']}) 容量 {event['capacity']}")


def read_int(prompt: str) -> int:
    while True:
        raw = input(prompt).strip()
        try:
            return int(raw)
        except ValueError:
            print(f"输入无效: {raw!r} 不是整数，请重新输入。")


def create_event_flow():
    title = input("活动名称: ")
    date = input("日期(YYYY-MM-DD): ")
    capacity = read_int("容量: ")
    event = events.create_event(title, date, capacity)
    print(f"已创建活动: {event['title']}")


def show_attendance_flow():
    event_id = int(input("活动 ID: "))
    try:
        rate = events.attendance_rate(event_id)
    except Exception as exc:
        print(f"计算失败: {exc}")
        return
    print(f"出勤率: {rate:.1f}%")


def show_member_report():
    report = reports.build_member_report(load_members())
    print(f"总人数: {report['total']}, 活跃: {report['active']}, 活跃率: {report['rate']:.1f}%")


def main():
    actions = {
        "1": show_members,
        "2": add_member_flow,
        "3": show_events,
        "4": create_event_flow,
        "5": show_attendance_flow,
        "6": show_member_report,
    }
    while True:
        print("\n社团活动管理器")
        print("1. 查看成员\n2. 添加成员\n3. 查看活动\n4. 创建活动\n5. 活动出勤率\n6. 成员统计\n0. 退出")
        choice = input("请选择: ").strip()
        if choice == "0":
            break
        action = actions.get(choice)
        if action is None:
            print("无效输入")
        else:
            action()


if __name__ == "__main__":
    main()
