"""メンバーの役割と当日の係のAPI

PATCH /api/members/<id>     役割・担当範囲・今日のゴール・調子を更新
PUT   /api/duties/<key>     係の担当者を決める
POST  /api/duties/rotate    進行役と記録係を次の人に交代
"""
from flask import Blueprint, jsonify

from extensions import db
from models import Duty, Member
from services.team import DUTY_DEFS, rotate

from .helpers import (
    current_workspace_id,
    get_or_404,
    get_workspace_duty_key,
    json_error,
    request_data,
)

bp = Blueprint("api_team", __name__, url_prefix="/api")

STATES = {"ok", "worry", "help"}
DUTY_KEYS = {k for k, *_ in DUTY_DEFS}


@bp.patch("/members/<member_id>")
def update_member(member_id):
    member = get_or_404(Member, member_id)
    data = request_data()
    for field, limit in (("role", 100), ("scope", 200), ("goal", 200)):
        if field in data:
            setattr(member, field, str(data[field]).strip()[:limit])
    if "state" in data:
        if data["state"] not in STATES:
            return json_error("state は ok / worry / help のどれかです")
        member.state = data["state"]
    db.session.commit()
    return jsonify(member.to_dict())


@bp.put("/duties/<key>")
def set_duty(key):
    if key not in DUTY_KEYS:
        return json_error("その係はありません", 404)
    member_id = request_data().get("member") or None
    workspace = current_workspace_id()
    if member_id and Member.query.filter_by(
        id=member_id,
        workspace_id=workspace,
    ).first() is None:
        return json_error("メンバーが見つかりません")
    stored_key = get_workspace_duty_key(key)
    duty = db.session.get(Duty, stored_key) or Duty(
        key=stored_key,
        workspace_id=workspace,
    )
    duty.member_id = member_id
    db.session.add(duty)
    db.session.commit()
    return jsonify(key=key, member=member_id or "")


@bp.post("/duties/rotate")
def rotate_duties():
    workspace = current_workspace_id()
    ids = [
        m.id
        for m in Member.query.filter_by(workspace_id=workspace).order_by(Member.sort)
    ]
    facil_key = get_workspace_duty_key("facil")
    note_key = get_workspace_duty_key("note")
    facil = db.session.get(Duty, facil_key) or Duty(
        key=facil_key,
        workspace_id=workspace,
    )
    note = db.session.get(Duty, note_key) or Duty(
        key=note_key,
        workspace_id=workspace,
    )
    facil.member_id = rotate(ids, facil.member_id)
    note.member_id = rotate(ids, note.member_id)
    if note.member_id == facil.member_id and len(ids) > 1:
        note.member_id = rotate(ids, note.member_id)
    db.session.add_all([facil, note])
    db.session.commit()
    return jsonify(facil=facil.member_id, note=note.member_id)
