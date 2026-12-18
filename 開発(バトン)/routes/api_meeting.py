"""ミーティングのAPI(アジェンダ・その場の記録・終了処理)

POST   /api/agenda              議題を追加
PATCH  /api/agenda/<id>         議題を完了にする
DELETE /api/agenda/<id>         議題を削除
POST   /api/notes               ミーティング中の記録を追加
DELETE /api/notes/<id>          記録を取り消す
POST   /api/meeting/start       開始時刻を記録
POST   /api/meeting/end         終了してタイムラインに保存
"""
from flask import Blueprint, jsonify

from extensions import db
from models import AgendaItem, Item, MeetingNote, Member, Project, now_ms

from .helpers import current_workspace_id, get_or_404, json_error, request_data

bp = Blueprint("api_meeting", __name__, url_prefix="/api")

NOTE_KINDS = {"decide", "todo", "block"}


@bp.post("/agenda")
def add_agenda():
    data = request_data()
    title = str(data.get("title", "")).strip()
    if not title:
        return json_error("議題が空です")
    try:
        minutes = max(1, min(60, int(data.get("minutes") or 5)))
    except (TypeError, ValueError):
        return json_error("minutes は数字で指定してください")
    workspace = current_workspace_id()
    last_sort_order = (
        db.session.query(db.func.max(AgendaItem.sort))
        .filter_by(workspace_id=workspace)
        .scalar()
        or 0
    )
    item = AgendaItem(
        title=title[:200],
        minutes=minutes,
        sort=last_sort_order + 1,
        workspace_id=workspace,
    )
    db.session.add(item)
    db.session.commit()
    return jsonify(item.to_dict()), 201


@bp.patch("/agenda/<int:agenda_id>")
def update_agenda(agenda_id):
    item = get_or_404(AgendaItem, agenda_id)
    status = request_data().get("status")
    if status not in ("todo", "done"):
        return json_error("status は todo / done です")
    item.status = status
    db.session.commit()
    return jsonify(item.to_dict())


@bp.delete("/agenda/<int:agenda_id>")
def delete_agenda(agenda_id):
    db.session.delete(get_or_404(AgendaItem, agenda_id))
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/notes")
def add_note():
    data = request_data()
    kind = data.get("k")
    text = str(data.get("tx", "")).strip()
    if kind not in NOTE_KINDS:
        return json_error("k は decide / todo / block のどれかです")
    if not text:
        return json_error("内容が空です")
    who = data.get("who") or ""
    workspace = current_workspace_id()
    if who:
        member = Member.query.filter_by(
            id=who,
            workspace_id=workspace,
        ).first()
        if member is None:
            return json_error("メンバーが見つかりません")
    note = MeetingNote(
        kind=kind,
        text=text[:500],
        who=who,
        why=str(data.get("why", "")).strip()[:500],
        alt=str(data.get("alt", "")).strip()[:500],
        ts=now_ms(),
        workspace_id=workspace,
    )
    db.session.add(note)
    db.session.commit()
    return jsonify(note.to_dict()), 201


@bp.delete("/notes/<int:note_id>")
def delete_note(note_id):
    db.session.delete(get_or_404(MeetingNote, note_id))
    db.session.commit()
    return jsonify(ok=True)


@bp.post("/meeting/start")
def start_meeting():
    project = Project.query.filter_by(
        workspace_id=current_workspace_id(),
    ).first()
    if project is None:
        return json_error("チームの開発ボードが見つかりません", 404)
    if not project.meet_start:
        project.meet_start = now_ms()
        db.session.commit()
    return jsonify(project.to_dict())


@bp.post("/meeting/end")
def end_meeting():
    workspace = current_workspace_id()
    project = Project.query.filter_by(workspace_id=workspace).first()
    if project is None:
        return json_error("チームの開発ボードが見つかりません", 404)
    notes = (
        MeetingNote.query.filter_by(workspace_id=workspace)
        .order_by(MeetingNote.ts)
        .all()
    )
    agenda_items = (
        AgendaItem.query.filter_by(workspace_id=workspace)
        .order_by(AgendaItem.sort)
        .all()
    )
    completed_titles = [
        item.title for item in agenda_items if item.status == "done"
    ]
    if not notes and not completed_titles:
        return json_error("記録がまだありません")

    note_counts = {
        kind: sum(1 for note in notes if note.kind == kind)
        for kind in NOTE_KINDS
    }
    db.session.add(
        Item(
            kind="meet",
            text="ミーティング:" + ("、".join(completed_titles) or "議題なし"),
            summary=(
                f"決定 {note_counts['decide']}件 / "
                f"TODO {note_counts['todo']}件 / "
                f"ブロッカー {note_counts['block']}件"
            ),
            ts=project.meet_start or now_ms(),
            workspace_id=workspace,
        )
    )
    for note in notes:
        db.session.add(
            Item(
                kind=note.kind,
                text=note.text,
                who=note.who,
                why=note.why,
                alt=note.alt,
                ts=note.ts,
                is_open=note.kind == "block",
                ok=False,
                workspace_id=workspace,
            )
        )
        db.session.delete(note)
    for agenda_item in agenda_items:
        agenda_item.status = "todo"
    project.meet_start = None
    db.session.commit()
    return jsonify(ok=True, summary=note_counts)
