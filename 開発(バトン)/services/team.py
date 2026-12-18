"""役割・係・仕事量のバランス・注意の通知"""
from .similarity import similarity

# 当日の係(キー, 名前, 説明)
DUTY_DEFS = [
    ("facil", "ミーティング進行", "議題とタイマーを回す"),
    ("note", "記録係", "決定事項・TODOを入力する"),
    ("time", "タイムキーパー", "締切から逆算して声をかける"),
    ("present", "発表者", "本番で話す"),
    ("demo", "デモ操作", "発表中にアプリを動かす"),
    ("submit", "提出担当", "フォーム・リポジトリURL・動画を提出"),
]


def member_loads(members, items):
    """メンバーごとの未完了TODO・完了TODO・ブロッカー解決数を集計する"""
    loads = {}
    for member in members:
        todos = [
            item
            for item in items
            if item.kind == "todo" and item.who == member.id
        ]
        helped = [
            item
            for item in items
            if (
                item.kind == "block"
                and not item.is_open
                and item.helper == member.id
                and item.who != member.id
            )
        ]
        loads[member.id] = {
            "o": sum(1 for todo in todos if not todo.ok),
            "d": sum(1 for todo in todos if todo.ok),
            "h": len(helped),
        }
    return loads


def suggest_member(text, members, loads):
    """担当範囲が近い人を選び、同程度なら未完了TODOが少ない人を選ぶ"""
    if not members:
        return ""
    ranked = sorted(
        members,
        key=lambda member: (
            -similarity(text, f"{member.role} {member.scope}"),
            loads[member.id]["o"],
        ),
    )
    return ranked[0].id


def build_alerts(members, duties, items, loads):
    alerts = []
    member_names = {member.id: member.name for member in members}

    for key, name, _ in DUTY_DEFS:
        if not duties.get(key):
            alerts.append(
                {
                    "red": True,
                    "text": f"「{name}」の係が決まっていません",
                    "go": "role",
                }
            )

    for member in members:
        if member.state == "help":
            alerts.append(
                {
                    "red": True,
                    "text": f"{member.name}さんが「助けて」を出しています",
                    "go": "todo",
                }
            )

    for item in items:
        if item.kind == "todo" and not item.who and not item.ok:
            suggested_member = suggest_member(item.text, members, loads)
            alerts.append(
                {
                    "text": (
                        f"担当なしのTODO「{item.text}」 "
                        f"役割から見ると"
                        f"{member_names.get(suggested_member, '')}さんが候補"
                    ),
                    "assign": item.id,
                    "to": suggested_member,
                }
            )

    if members:
        for member in members:
            if loads[member.id]["o"] == 0:
                alerts.append(
                    {
                        "text": (
                            f"{member.name}さんの未完了TODOがありません。"
                            "手が空いているかもしれません"
                        ),
                        "go": "role",
                    }
                )
        busiest_member = max(members, key=lambda member: loads[member.id]["o"])
        open_todo_count = loads[busiest_member.id]["o"]
        if open_todo_count >= 3:
            alerts.append(
                {
                    "text": (
                        f"{busiest_member.name}さんに未完了TODOが"
                        f"{open_todo_count}件集中しています"
                    ),
                    "go": "role",
                }
            )

    return alerts


def rotate(member_ids, current):
    """係のローテーションで次のメンバーを返す"""
    if not member_ids:
        return None
    if current not in member_ids:
        return member_ids[0]
    return member_ids[(member_ids.index(current) + 1) % len(member_ids)]
