"""バトンAPIのルート間で共有する関数"""
from flask import abort, g, jsonify, request


def request_data():
    """リクエストJSONがdictなら返し、それ以外は空のdictを返す"""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def json_error(message, status=400):
    return jsonify(error=message), status


def get_or_404(model, object_id):
    obj = model.query.filter_by(
        id=object_id,
        workspace_id=getattr(g, "baton_workspace_id", None),
    ).first()
    if obj is None:
        abort(404)
    return obj


def current_workspace_id():
    return getattr(g, "baton_workspace_id", None)


def get_workspace_duty_key(key):
    workspace = current_workspace_id()
    return f"{workspace}:{key}" if workspace is not None else key
