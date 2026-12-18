"""詰まったときのヒントとハマりどころ辞書のAPI

GET  /api/similar?q=...&skip=<id>   入力中の文章に似た、過去の解決例
GET  /api/dict?q=...                ハマりどころ辞書の検索
GET  /api/hints/<blocker_id>        過去の解決例・使えそうな技術・基本の手法
POST /api/hints/<blocker_id>/ai     Claudeに解決案を聞く(APIキーがあるときだけ)
"""
import json

from flask import Blueprint, current_app, jsonify, request

from extensions import db
from models import Item
from services.ai import AIUnavailable, ask_claude
from services.knowledge import build_dict, hints_for, search_dict
from services.similarity import find_similar

from .helpers import current_workspace_id, get_or_404, json_error

bp = Blueprint("api_hints", __name__, url_prefix="/api")


def _entries():
    return build_dict(
        Item.query.filter_by(workspace_id=current_workspace_id()).all()
    )


@bp.get("/similar")
def similar():
    skip = request.args.get("skip", type=int)
    return jsonify(find_similar(request.args.get("q", ""), _entries(), skip_id=skip))


@bp.get("/dict")
def dictionary():
    return jsonify(search_dict(_entries(), request.args.get("q", "")))


@bp.get("/hints/<int:item_id>")
def hints(item_id):
    blocker = get_or_404(Item, item_id)
    if blocker.kind != "block":
        return json_error("ブロッカーではありません")
    result = hints_for(blocker, _entries())
    result["ai"] = blocker.ai
    return jsonify(result)


@bp.post("/hints/<int:item_id>/ai")
def ask_ai(item_id):
    blocker = get_or_404(Item, item_id)
    if blocker.kind != "block":
        return json_error("ブロッカーではありません")

    decision_items = (
        Item.query.filter_by(
            kind="decide",
            workspace_id=current_workspace_id(),
        )
        .order_by(Item.ts)
    )
    decisions = [
        f"{i.text}(理由:{i.why})" if i.why else i.text
        for i in decision_items
    ]
    past = [f"{e['p']} → {e['s']}" for e in _entries() if e["s"]][:8]
    try:
        result = ask_claude(
            current_app.config["ANTHROPIC_API_KEY"],
            current_app.config["CLAUDE_MODEL"],
            blocker.text,
            decisions,
            past,
        )
    except AIUnavailable as e:
        return json_error(str(e), 503)
    except Exception as e:  # ネットワークエラーや応答の形が想定外のとき
        current_app.logger.exception("Claude API error")
        return json_error(
            f"Claudeから回答を取得できませんでした: {e.__class__.__name__}",
            502,
        )

    blocker.ai_json = json.dumps(result, ensure_ascii=False)
    db.session.commit()
    return jsonify(result)
