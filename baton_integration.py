"""Mount the Baton team workspace inside the hackathon application."""
import hashlib
import os
import sys
from datetime import datetime
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_wtf.csrf import generate_csrf, validate_csrf
from sqlalchemy import inspect
from wtforms.validators import ValidationError


BATON_ROOT = Path(__file__).resolve().parents[2] / "開発(バトン)"
if str(BATON_ROOT) not in sys.path:
    sys.path.insert(0, str(BATON_ROOT))

from extensions import db as baton_db
from models import AgendaItem, Duty, Item, Member, MeetingNote, Project
from routes.api_hints import bp as hints_bp
from routes.api_items import bp as items_bp
from routes.api_meeting import bp as meeting_bp
from routes.api_state import bp as state_bp
from routes.api_team import bp as team_bp
from services.team import DUTY_DEFS


WORKSPACE_MODELS = (Project, Member, Duty, AgendaItem, MeetingNote, Item)
MEMBER_COLORS = ("#3858d6", "#15aabf", "#e67700", "#7950f2", "#2b8a3e")


def _workspace_for_request():
    if request.endpoint == "baton_ui.workspace":
        return request.view_args["team_id"]
    return request.args.get("workspace", type=int)


def _deadline_for_team(team):
    deadline = team["submission_deadline"]
    if not deadline:
        deadline = f"{team['event_date']}T{team['event_time'] or '00:00'}"
    elif len(deadline) == 10:
        deadline = f"{deadline}T{team['event_time'] or '00:00'}"
    try:
        return int(datetime.fromisoformat(deadline).timestamp() * 1000)
    except (TypeError, ValueError):
        return int(datetime.now().timestamp() * 1000)


def _sync_workspace(team_id, get_main_db):
    team = get_main_db().execute(
        """
        SELECT teams.id, teams.name,
               COALESCE(Taikai.submission_deadline, Taikai.hizuke,
                        Taikaikizon.hizuke) AS submission_deadline,
               COALESCE(Taikai.hizuke, Taikaikizon.hizuke) AS event_date,
               COALESCE(Taikai.zikann, Taikaikizon.zikann) AS event_time
        FROM teams
        LEFT JOIN Taikai ON Taikai.id = teams.taikai_id
        LEFT JOIN Taikaikizon ON Taikaikizon.id = teams.taikaikizon_id
        WHERE teams.id = ?
        """,
        (team_id,),
    ).fetchone()
    if team is None:
        abort(404)

    workspace = Project.query.filter_by(workspace_id=team_id).first()
    if workspace is None:
        workspace = Project(workspace_id=team_id, name=team["name"])
        baton_db.session.add(workspace)
    workspace.name = team["name"]
    workspace.deadline = _deadline_for_team(team)

    joined_members = get_main_db().execute(
        """
        SELECT team_members.user_id, team_members.role, team_members.part,
               users.name
        FROM team_members
        JOIN users ON users.id = team_members.user_id
        WHERE team_members.team_id = ? AND team_members.status = 'joined'
        ORDER BY CASE team_members.role WHEN 'leader' THEN 0 ELSE 1 END,
                 users.name
        """,
        (team_id,),
    ).fetchall()
    for sort, row in enumerate(joined_members):
        member_id = hashlib.sha256(
            f"{team_id}:{row['user_id']}".encode("utf-8")
        ).hexdigest()[:32]
        member = baton_db.session.get(Member, member_id)
        if member is None:
            member = Member(
                id=member_id,
                workspace_id=team_id,
                name=row["name"],
                color=MEMBER_COLORS[sort % len(MEMBER_COLORS)],
                role="チームリーダー" if row["role"] == "leader" else "メンバー",
                scope=row["part"] or "",
                sort=sort,
            )
            baton_db.session.add(member)
        else:
            member.name = row["name"]
            member.sort = sort

    baton_db.session.commit()


def _is_baton_request():
    blueprint = (request.endpoint or "").partition(".")[0]
    return request.endpoint == "baton_ui.workspace" or blueprint in {
        "api_state",
        "api_items",
        "api_team",
        "api_meeting",
        "api_hints",
    }


def _ensure_workspace_columns(app):
    with app.app_context():
        baton_db.create_all()
        inspector = inspect(baton_db.engine)
        for model in WORKSPACE_MODELS:
            table = model.__tablename__
            columns = {column["name"] for column in inspector.get_columns(table)}
            if "workspace_id" not in columns:
                with baton_db.engine.begin() as connection:
                    connection.exec_driver_sql(
                        f"ALTER TABLE {table} ADD COLUMN workspace_id INTEGER"
                    )


def register_baton(app, get_main_db):
    baton_path = Path(
        os.environ.get(
            "BATON_DATABASE_PATH",
            str(Path(app.instance_path) / "baton.db"),
        )
    )
    baton_path.parent.mkdir(parents=True, exist_ok=True)
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{baton_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["ANTHROPIC_API_KEY"] = os.environ.get("ANTHROPIC_API_KEY", "")
    app.config["CLAUDE_MODEL"] = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")
    # 「Reviveに投稿」ボタンの行き先。同じサイトの /showcase/ にする
    app.config["REVIVE_URL"] = os.environ.get("REVIVE_URL", "/showcase/")
    baton_db.init_app(app)

    workspace_bp = Blueprint(
        "baton_ui",
        __name__,
        url_prefix="/baton",
        template_folder=str(BATON_ROOT / "templates"),
        static_folder=str(BATON_ROOT / "static"),
        static_url_path="/static",
    )

    @workspace_bp.get("/<int:team_id>/", strict_slashes=False)
    def workspace(team_id):
        member = get_main_db().execute(
            """
            SELECT role FROM team_members
            WHERE team_id = ? AND user_id = ? AND status = 'joined'
            """,
            (team_id, session["user_id"]),
        ).fetchone()
        return render_template(
            "baton_workspace.html",
            baton_team_id=team_id,
            baton_can_reset=bool(member and member["role"] == "leader"),
            baton_csrf_token=generate_csrf(),
        )

    app.register_blueprint(workspace_bp)
    for blueprint in (state_bp, items_bp, team_bp, meeting_bp, hints_bp):
        app.register_blueprint(blueprint)
    _ensure_workspace_columns(app)

    @app.before_request
    def require_baton_team_membership():
        if not _is_baton_request():
            return None

        is_page = request.endpoint == "baton_ui.workspace"
        if not session.get("user_id"):
            if is_page:
                flash("チーム開発ボードを使うにはログインしてください。", "warning")
                return redirect(url_for("login"))
            return jsonify(error="ログインが必要です。"), 401

        team_id = _workspace_for_request()
        if not team_id:
            return jsonify(error="チームを指定してください。"), 400

        member = get_main_db().execute(
            """
            SELECT role FROM team_members
            WHERE team_id = ? AND user_id = ? AND status = 'joined'
            """,
            (team_id, session["user_id"]),
        ).fetchone()
        if member is None:
            if is_page:
                abort(403)
            return jsonify(error="このチームのメンバーのみ利用できます。"), 403

        g.baton_workspace_id = team_id
        g.baton_can_reset = member["role"] == "leader"
        if request.endpoint == "api_state.reset_data" and not g.baton_can_reset:
            return jsonify(error="ボードのリセットはチームリーダーのみ実行できます。"), 403

        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            try:
                validate_csrf(request.headers.get("X-CSRFToken"))
            except ValidationError:
                return jsonify(error="リクエストの有効期限が切れました。ページを再読み込みしてください。"), 400

        _sync_workspace(team_id, get_main_db)
        return None

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(405)
    def baton_json_errors(error):
        if request.path.startswith("/api/"):
            return jsonify(error=getattr(error, "description", "エラーが発生しました")), error.code
        return error
