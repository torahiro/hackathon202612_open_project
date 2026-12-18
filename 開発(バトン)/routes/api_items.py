"""記録(決定・TODO・ブロッカー・引き継ぎ・辞書)のAPI

POST  /api/items                    記録を追加
PATCH /api/items/<id>               TODOの完了・担当の変更
POST  /api/blockers/<id>/resolve    ブロッカーを解決済みにする(解決方法は辞書に入る)
"""
from flask import Blueprint, jsonify

from extensions import db
from models import Item, Member, now_ms

from .helpers import current_workspace_id, get_or_404, json_error, request_data

bp = Blueprint("api_items", __name__, url_prefix="/api")

CREATABLE = {"decide", "todo", "block", "hand", "tip"}


def _valid_member(member_id):
    return not member_id or Member.query.filter_by(
        id=member_id,
        workspace_id=current_workspace_id(),
    ).first() is not None


@bp.post("/items")
def create_item():
    data = request_data()
    kind = data.get("k")
    if kind not in CREATABLE:
        return json_error(
            "k は decide / todo / block / hand / tip のどれかにしてください"
        )

    if kind == "hand":
        has_handoff_content = any(
            str(data.get(field, "")).strip()
            for field in ("done", "wip", "stuck", "next")
        )
        if not has_handoff_content:
            return json_error("引き継ぎの内容が空です")
    elif not str(data.get("tx", "")).strip():
        return json_error("内容が空です")
    if kind == "tip" and not str(data.get("sol", "")).strip():
        return json_error("解決方法が空です")

    for field in ("who", "to", "helper"):
        if not _valid_member(data.get(field)):
            return json_error(f"{field} のメンバーが見つかりません")

    data.pop("ts", None)
    item = Item.from_payload(data)
    item.ts = now_ms()
    item.workspace_id = current_workspace_id()
    db.session.add(item)
    db.session.commit()
    return jsonify(item.to_dict()), 201


@bp.patch("/items/<int:item_id>")
def update_item(item_id):
    item = get_or_404(Item, item_id)
    data = request_data()
    if "ok" in data and item.kind == "todo":
        item.ok = bool(data["ok"])
    if "who" in data:
        if not _valid_member(data["who"]):
            return json_error("メンバーが見つかりません")
        item.who = data["who"] or ""
    db.session.commit()
    return jsonify(item.to_dict())


@bp.post("/blockers/<int:item_id>/resolve")
def resolve_blocker(item_id):
    item = get_or_404(Item, item_id)
    if item.kind != "block":
        return json_error("ブロッカーではありません")
    data = request_data()
    sol = str(data.get("sol", "")).strip()
    if not sol:
        return json_error("どう解決したかを書いてください")
    helper = data.get("helper") or item.who
    if not _valid_member(helper):
        return json_error("メンバーが見つかりません")

    item.is_open = False
    item.sol = sol
    item.sol_at = now_ms()
    item.helper = helper
    db.session.commit()
    return jsonify(item.to_dict())
