"""画面とAPIのBlueprintを登録する"""
from flask import jsonify, request, current_app
from flask_wtf.csrf import validate_csrf
from wtforms.validators import ValidationError

from .api_hints import bp as hints_bp
from .api_items import bp as items_bp
from .api_meeting import bp as meeting_bp
from .api_state import bp as state_bp
from .api_team import bp as team_bp
from .pages import bp as pages_bp


def register_blueprints(app):
    blueprints = (pages_bp, state_bp, items_bp, team_bp, meeting_bp, hints_bp)
    for blueprint in blueprints:
        app.register_blueprint(blueprint)

    @app.before_request
    def protect_mutating_requests():
        if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return None
        if current_app.config.get("TESTING"):
            return None
        if request.endpoint is None:
            return None
        try:
            validate_csrf(request.headers.get("X-CSRFToken"))
        except ValidationError:
            if request.path.startswith("/api/"):
                return jsonify(error="リクエストの有効期限が切れました。ページを再読み込みしてください。"), 400
            return jsonify(error="CSRF検証に失敗しました。"), 400
        return None

    @app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    def handle_http_error(error):
        if request.path.startswith("/api/"):
            return (
                jsonify(
                    error=getattr(error, "description", "エラーが発生しました")
                ),
                getattr(error, "code", 500),
            )
        return error

    for code in (400, 404, 405):
        app.register_error_handler(code, handle_http_error)
