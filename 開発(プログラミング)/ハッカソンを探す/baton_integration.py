"""Mount the Baton team workspace inside the hackathon application."""
import hashlib
import math
import os
import secrets
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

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
from models import (
    AgendaItem,
    Duty,
    HEALTH_CONDITIONS,
    HEALTH_MOODS,
    HEALTH_REMINDERS,
    HealthCheckIn,
    HealthReminder,
    IcebreakerAnswer,
    QuizAnswer,
    WEREWOLF_ROLES,
    WerewolfGame,
    WerewolfPlayer,
    daily_icebreaker,
    daily_quiz,
    Item,
    Member,
    MeetingNote,
    Project,
    QuizAnswer,
    now_ms,
)
from routes.api_hints import bp as hints_bp
from routes.api_items import bp as items_bp
from routes.api_meeting import bp as meeting_bp
from routes.api_state import bp as state_bp
from routes.api_team import bp as team_bp
from services.team import DUTY_DEFS


WORKSPACE_MODELS = (
    Project,
    Member,
    Duty,
    AgendaItem,
    MeetingNote,
    Item,
    HealthCheckIn,
    HealthReminder,
    IcebreakerAnswer,
    QuizAnswer,
    WerewolfGame,
    WerewolfPlayer,
)
MEMBER_COLORS = ("#3858d6", "#15aabf", "#e67700", "#7950f2", "#2b8a3e")
HEALTH_TIMEZONE = ZoneInfo("Asia/Tokyo")


def _workspace_for_request():
    if request.endpoint in {
        "baton_ui.workspace",
        "baton_ui.health",
        "baton_ui.icebreaker",
        "baton_ui.games",
        "baton_ui.quiz",
        "baton_ui.werewolf",
    }:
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
    return request.endpoint in {
        "baton_ui.workspace",
        "baton_ui.health",
        "baton_ui.icebreaker",
        "baton_ui.games",
        "baton_ui.quiz",
        "baton_ui.werewolf",
    } or blueprint in {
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

    @workspace_bp.route("/<int:team_id>/health", methods=["GET", "POST"])
    def health(team_id):
        today = datetime.now(HEALTH_TIMEZONE).date()
        today_text = today.isoformat()
        cutoff_day = (today - timedelta(days=6)).isoformat()
        current_time = now_ms()
        HealthCheckIn.query.filter(
            HealthCheckIn.workspace_id == team_id,
            HealthCheckIn.day < cutoff_day,
        ).delete(synchronize_session=False)
        HealthReminder.query.filter(
            HealthReminder.workspace_id == team_id,
            HealthReminder.created_at < current_time - 24 * 60 * 60 * 1000,
        ).delete(synchronize_session=False)
        baton_db.session.commit()

        user_id = session["user_id"]
        member_id = hashlib.sha256(
            f"{team_id}:{user_id}".encode("utf-8")
        ).hexdigest()[:32]
        member = Member.query.filter_by(
            workspace_id=team_id,
            id=member_id,
        ).first()
        if member is None:
            abort(403)

        if request.method == "POST":
            action = request.form.get("action")
            if action == "reminder":
                reminder_type = request.form.get("reminder_type", "")
                if reminder_type not in HEALTH_REMINDERS:
                    flash("リマインドの種類を選択してください。", "danger")
                else:
                    baton_db.session.add(
                        HealthReminder(
                            workspace_id=team_id,
                            user_id=user_id,
                            member_id=member_id,
                            reminder_type=reminder_type,
                            created_at=current_time,
                        )
                    )
                    baton_db.session.commit()
                    flash("チームに休憩リマインドを共有しました。", "success")
            elif action == "checkin":
                condition = request.form.get("condition", "")
                mood = request.form.get("mood", "")
                try:
                    sleep_hours = float(request.form.get("sleep_hours", ""))
                    water_cups = int(request.form.get("water_cups", ""))
                    work_minutes = int(request.form.get("work_minutes", ""))
                    break_minutes = int(request.form.get("break_minutes", ""))
                    valid_numbers = (
                        math.isfinite(sleep_hours)
                        and 0 <= sleep_hours <= 24
                        and 0 <= water_cups <= 30
                        and 0 <= work_minutes <= 1440
                        and 0 <= break_minutes <= 1440
                    )
                except (TypeError, ValueError):
                    valid_numbers = False

                if condition not in HEALTH_CONDITIONS or mood not in HEALTH_MOODS:
                    flash("体調と気分を選択してください。", "danger")
                elif not valid_numbers:
                    flash(
                        "睡眠は0〜24時間、水分は0〜30杯、作業・休憩時間は0〜1440分で入力してください。",
                        "danger",
                    )
                else:
                    checkin = HealthCheckIn.query.filter_by(
                        workspace_id=team_id,
                        user_id=user_id,
                        day=today_text,
                    ).first()
                    if checkin is None:
                        checkin = HealthCheckIn(
                            workspace_id=team_id,
                            user_id=user_id,
                            member_id=member_id,
                            day=today_text,
                        )
                        baton_db.session.add(checkin)
                    checkin.member_id = member_id
                    checkin.condition = condition
                    checkin.mood = mood
                    checkin.sleep_hours = sleep_hours
                    checkin.water_cups = water_cups
                    checkin.work_minutes = work_minutes
                    checkin.break_minutes = break_minutes
                    checkin.updated_at = current_time
                    baton_db.session.commit()
                    flash("今日の健康記録をチームに共有しました。", "success")
            elif action == "delete":
                checkin = HealthCheckIn.query.filter_by(
                    workspace_id=team_id,
                    user_id=user_id,
                    day=today_text,
                ).first()
                if checkin:
                    baton_db.session.delete(checkin)
                    baton_db.session.commit()
                    flash("今日の健康記録を削除しました。", "success")
                else:
                    flash("削除できる今日の記録はありません。", "info")
            else:
                abort(400, description="健康管理の操作を確認できませんでした。")
            return redirect(url_for("baton_ui.health", team_id=team_id))

        checkin = HealthCheckIn.query.filter_by(
            workspace_id=team_id,
            user_id=user_id,
            day=today_text,
        ).first()
        checkins = HealthCheckIn.query.filter_by(
            workspace_id=team_id,
            day=today_text,
        ).order_by(HealthCheckIn.updated_at.desc()).all()
        member_names = {
            entry.id: entry.name
            for entry in Member.query.filter(
                Member.workspace_id == team_id,
                Member.id.in_([entry.member_id for entry in checkins]),
            ).all()
        } if checkins else {}
        team_checkins = [
            {
                "name": member_names.get(entry.member_id, "チームメンバー"),
                "is_self": entry.user_id == user_id,
                "condition": HEALTH_CONDITIONS[entry.condition],
                "mood": HEALTH_MOODS[entry.mood],
                "sleep_hours": entry.sleep_hours,
                "water_cups": entry.water_cups,
                "work_minutes": entry.work_minutes,
                "break_minutes": entry.break_minutes,
                "updated_at": datetime.fromtimestamp(
                    entry.updated_at / 1000,
                    HEALTH_TIMEZONE,
                ).strftime("%H:%M"),
            }
            for entry in checkins
        ]
        reminders = HealthReminder.query.filter_by(
            workspace_id=team_id,
        ).filter(
            HealthReminder.created_at >= current_time - 24 * 60 * 60 * 1000
        ).order_by(HealthReminder.created_at.desc()).limit(10).all()
        reminder_member_names = {
            entry.id: entry.name
            for entry in Member.query.filter(
                Member.workspace_id == team_id,
                Member.id.in_([reminder.member_id for reminder in reminders]),
            ).all()
        } if reminders else {}
        team_reminders = [
            {
                "name": reminder_member_names.get(item.member_id, "チームメンバー"),
                "text": HEALTH_REMINDERS.get(
                    item.reminder_type,
                    HEALTH_REMINDERS["check_in"],
                ),
                "created_at": datetime.fromtimestamp(
                    item.created_at / 1000,
                    HEALTH_TIMEZONE,
                ).strftime("%H:%M"),
            }
            for item in reminders
        ]
        return render_template(
            "health_workspace.html",
            team_id=team_id,
            today=today_text,
            checkin=checkin,
            team_checkins=team_checkins,
            team_reminders=team_reminders,
            health_csrf_token=generate_csrf(),
            condition_choices=HEALTH_CONDITIONS,
            mood_choices=HEALTH_MOODS,
            reminder_choices=HEALTH_REMINDERS,
        )

    @workspace_bp.route("/<int:team_id>/icebreaker", methods=["GET", "POST"])
    def icebreaker(team_id):
        today = datetime.now(HEALTH_TIMEZONE).date()
        today_text = today.isoformat()
        cutoff_day = (today - timedelta(days=6)).isoformat()
        IcebreakerAnswer.query.filter(
            IcebreakerAnswer.workspace_id == team_id,
            IcebreakerAnswer.day < cutoff_day,
        ).delete(synchronize_session=False)
        baton_db.session.commit()

        user_id = session["user_id"]
        member_id = hashlib.sha256(
            f"{team_id}:{user_id}".encode("utf-8")
        ).hexdigest()[:32]
        member = Member.query.filter_by(
            workspace_id=team_id,
            id=member_id,
        ).first()
        if member is None:
            abort(403)

        prompt_id, prompt = daily_icebreaker(team_id, today_text)
        if request.method == "POST":
            action = request.form.get("action")
            response_text = (
                "パスします"
                if action == "pass"
                else request.form.get("response", "").strip()
            )
            if action not in {"answer", "pass"}:
                abort(400, description="アイスブレイクの操作を確認できませんでした。")
            if not response_text:
                flash("回答を入力するか、「パス」を選んでください。", "warning")
            elif len(response_text) > 280:
                flash("回答は280文字以内で入力してください。", "danger")
            else:
                answer = IcebreakerAnswer.query.filter_by(
                    workspace_id=team_id,
                    user_id=user_id,
                    day=today_text,
                ).first()
                if answer is None:
                    answer = IcebreakerAnswer(
                        workspace_id=team_id,
                        user_id=user_id,
                        member_id=member_id,
                        day=today_text,
                        prompt_id=prompt_id,
                    )
                    baton_db.session.add(answer)
                answer.member_id = member_id
                answer.prompt_id = prompt_id
                answer.response = response_text
                answer.updated_at = now_ms()
                baton_db.session.commit()
                flash("今日のお題に回答しました。チームの共通点を探してみましょう。", "success")
            return redirect(url_for("baton_ui.icebreaker", team_id=team_id))

        answer = IcebreakerAnswer.query.filter_by(
            workspace_id=team_id,
            user_id=user_id,
            day=today_text,
        ).first()
        answers = IcebreakerAnswer.query.filter_by(
            workspace_id=team_id,
            day=today_text,
            prompt_id=prompt_id,
        ).order_by(IcebreakerAnswer.updated_at, IcebreakerAnswer.id).all()
        member_names = {
            entry.id: entry.name
            for entry in Member.query.filter(
                Member.workspace_id == team_id,
                Member.id.in_([entry.member_id for entry in answers]),
            ).all()
        } if answers else {}
        team_answers = [
            {
                "name": member_names.get(entry.member_id, "チームメンバー"),
                "response": entry.response,
                "is_self": entry.user_id == user_id,
            }
            for entry in answers
        ]
        return render_template(
            "icebreaker_workspace.html",
            team_id=team_id,
            today=today_text,
            prompt=prompt,
            answer=answer,
            answers=team_answers,
            icebreaker_csrf_token=generate_csrf(),
        )

    @workspace_bp.get("/<int:team_id>/games")
    def games(team_id):
        return render_template("team_games.html", team_id=team_id)

    @workspace_bp.route("/<int:team_id>/quiz", methods=["GET", "POST"])
    def quiz(team_id):
        today = datetime.now(HEALTH_TIMEZONE).date()
        today_text = today.isoformat()
        cutoff_day = (today - timedelta(days=6)).isoformat()
        QuizAnswer.query.filter(
            QuizAnswer.workspace_id == team_id,
            QuizAnswer.day < cutoff_day,
        ).delete(synchronize_session=False)
        baton_db.session.commit()

        user_id = session["user_id"]
        member_id = hashlib.sha256(
            f"{team_id}:{user_id}".encode("utf-8")
        ).hexdigest()[:32]
        member = Member.query.filter_by(
            workspace_id=team_id,
            id=member_id,
        ).first()
        if member is None:
            abort(403)

        questions = daily_quiz(team_id, today_text)
        if request.method == "POST":
            existing = QuizAnswer.query.filter_by(
                workspace_id=team_id,
                user_id=user_id,
                day=today_text,
            ).count()
            if existing:
                flash("今日のクイズには回答済みです。", "info")
                return redirect(url_for("baton_ui.quiz", team_id=team_id))

            choices = []
            for question in questions:
                raw_choice = request.form.get(f"question_{question['id']}", "")
                try:
                    choice_index = int(raw_choice)
                except (TypeError, ValueError):
                    choice_index = -1
                if not 0 <= choice_index < len(question["choices"]):
                    flash("すべての問題に回答を選んでください。", "warning")
                    return redirect(url_for("baton_ui.quiz", team_id=team_id))
                choices.append((question, choice_index))

            for question, choice_index in choices:
                baton_db.session.add(
                    QuizAnswer(
                        workspace_id=team_id,
                        user_id=user_id,
                        member_id=member_id,
                        day=today_text,
                        question_id=question["id"],
                        choice_index=choice_index,
                        is_correct=choice_index == question["correct_index"],
                        updated_at=now_ms(),
                    )
                )
            baton_db.session.commit()
            flash("クイズを採点しました。チームのスコアを確認しましょう。", "success")
            return redirect(url_for("baton_ui.quiz", team_id=team_id))

        user_answers = QuizAnswer.query.filter_by(
            workspace_id=team_id,
            user_id=user_id,
            day=today_text,
        ).all()
        answers_by_question = {
            answer.question_id: answer for answer in user_answers
        }
        completed = len(answers_by_question) == len(questions)
        score = sum(answer.is_correct for answer in user_answers) if completed else None

        team_answers = QuizAnswer.query.filter_by(
            workspace_id=team_id,
            day=today_text,
        ).all()
        scores = {}
        for answer in team_answers:
            player_score = scores.setdefault(
                answer.user_id,
                {"member_id": answer.member_id, "answered": 0, "score": 0},
            )
            player_score["answered"] += 1
            player_score["score"] += int(answer.is_correct)
        completed_scores = [
            {"user_id": player_id, **result}
            for player_id, result in scores.items()
            if result["answered"] == len(questions)
        ]
        score_names = {
            entry.id: entry.name
            for entry in Member.query.filter(
                Member.workspace_id == team_id,
                Member.id.in_(
                    [result["member_id"] for result in completed_scores]
                ),
            ).all()
        } if completed_scores else {}
        leaderboard = sorted(
            (
                {
                    "name": score_names.get(
                        result["member_id"],
                        "チームメンバー",
                    ),
                    "score": result["score"],
                    "is_self": result["user_id"] == user_id,
                }
                for result in completed_scores
            ),
            key=lambda result: (-result["score"], result["name"]),
        )
        return render_template(
            "quiz_workspace.html",
            team_id=team_id,
            today=today_text,
            questions=questions,
            answers_by_question=answers_by_question,
            completed=completed,
            score=score,
            leaderboard=leaderboard,
            quiz_csrf_token=generate_csrf(),
        )

    @workspace_bp.route("/<int:team_id>/werewolf", methods=["GET", "POST"])
    def werewolf(team_id):
        today_ms = now_ms()
        cutoff_ms = today_ms - 7 * 24 * 60 * 60 * 1000
        expired_games = WerewolfGame.query.filter(
            WerewolfGame.workspace_id == team_id,
            WerewolfGame.created_at < cutoff_ms,
        ).all()
        expired_game_ids = [game.id for game in expired_games]
        if expired_game_ids:
            WerewolfPlayer.query.filter(
                WerewolfPlayer.game_id.in_(expired_game_ids)
            ).delete(synchronize_session=False)
            WerewolfGame.query.filter(
                WerewolfGame.id.in_(expired_game_ids)
            ).delete(synchronize_session=False)
            baton_db.session.commit()

        user_id = session["user_id"]
        member_id = hashlib.sha256(
            f"{team_id}:{user_id}".encode("utf-8")
        ).hexdigest()[:32]
        member = Member.query.filter_by(
            workspace_id=team_id,
            id=member_id,
        ).first()
        if member is None:
            abort(403)

        def find_current_game():
            return (
                WerewolfGame.query.filter_by(workspace_id=team_id)
                .filter(WerewolfGame.status.in_(("lobby", "discussion")))
                .order_by(WerewolfGame.id.desc())
                .first()
                or WerewolfGame.query.filter_by(workspace_id=team_id)
                .order_by(WerewolfGame.id.desc())
                .first()
            )

        game = find_current_game()
        if request.method == "POST":
            action = request.form.get("action", "")
            if action == "create":
                if game and game.status in {"lobby", "discussion"}:
                    flash("進行中の人狼ゲームがあります。そちらに参加してください。", "warning")
                else:
                    game = WerewolfGame(
                        workspace_id=team_id,
                        created_by=user_id,
                        status="lobby",
                        created_at=today_ms,
                    )
                    baton_db.session.add(game)
                    baton_db.session.flush()
                    baton_db.session.add(
                        WerewolfPlayer(
                            game_id=game.id,
                            workspace_id=team_id,
                            user_id=user_id,
                            member_id=member_id,
                        )
                    )
                    baton_db.session.commit()
                    flash("人狼ゲームのロビーを作りました。チームメンバーを招待しましょう。", "success")
            elif action == "join":
                if not game or game.status != "lobby":
                    flash("参加できるロビーがありません。", "warning")
                else:
                    existing = WerewolfPlayer.query.filter_by(
                        game_id=game.id,
                        user_id=user_id,
                    ).first()
                    player_count = WerewolfPlayer.query.filter_by(
                        game_id=game.id
                    ).count()
                    if existing:
                        flash("すでにロビーに参加しています。", "info")
                    elif player_count >= 8:
                        flash("人狼ゲームは8人までです。", "warning")
                    else:
                        baton_db.session.add(
                            WerewolfPlayer(
                                game_id=game.id,
                                workspace_id=team_id,
                                user_id=user_id,
                                member_id=member_id,
                            )
                        )
                        baton_db.session.commit()
                        flash("ロビーに参加しました。", "success")
            elif action == "start":
                if not game or game.status != "lobby":
                    flash("開始できるロビーがありません。", "warning")
                elif game.created_by != user_id and member.role != "チームリーダー":
                    abort(403)
                else:
                    players = WerewolfPlayer.query.filter_by(
                        game_id=game.id
                    ).all()
                    if len(players) < 3:
                        flash("人狼ゲームは3人以上で開始できます。", "warning")
                    else:
                        wolf_count = 2 if len(players) >= 6 else 1
                        roles = ["werewolf"] * wolf_count + [
                            "villager"
                        ] * (len(players) - wolf_count)
                        secrets.SystemRandom().shuffle(roles)
                        for player, role in zip(players, roles):
                            player.role = role
                        game.status = "discussion"
                        baton_db.session.commit()
                        flash("ゲーム開始！自分の役職を確認して議論しましょう。", "success")
            elif action == "vote":
                if not game or game.status != "discussion":
                    flash("投票できるゲームではありません。", "warning")
                else:
                    voter = WerewolfPlayer.query.filter_by(
                        game_id=game.id,
                        user_id=user_id,
                    ).first()
                    try:
                        target_user_id = int(request.form.get("target_user_id", ""))
                    except (TypeError, ValueError):
                        target_user_id = -1
                    target = WerewolfPlayer.query.filter_by(
                        game_id=game.id,
                        user_id=target_user_id,
                    ).first()
                    if voter is None:
                        abort(403)
                    if voter.vote_user_id is not None:
                        flash("投票はすでに受け付けています。", "info")
                    elif target is None or target_user_id == user_id:
                        flash("自分以外のゲーム参加者に投票してください。", "warning")
                    else:
                        voter.vote_user_id = target_user_id
                        players = WerewolfPlayer.query.filter_by(
                            game_id=game.id
                        ).all()
                        if all(player.vote_user_id is not None for player in players):
                            vote_counts = Counter(
                                player.vote_user_id for player in players
                            )
                            highest = max(vote_counts.values())
                            eliminated_ids = [
                                target_id
                                for target_id, count in vote_counts.items()
                                if count == highest
                            ]
                            eliminated_id = (
                                eliminated_ids[0]
                                if len(eliminated_ids) == 1
                                else None
                            )
                            eliminated = next(
                                (
                                    player
                                    for player in players
                                    if player.user_id == eliminated_id
                                ),
                                None,
                            )
                            game.winner = (
                                "villagers"
                                if eliminated and eliminated.role == "werewolf"
                                else "werewolves"
                            )
                            game.status = "finished"
                        baton_db.session.commit()
                        flash("投票を受け付けました。", "success")
            else:
                abort(400, description="人狼ゲームの操作を確認できませんでした。")
            return redirect(url_for("baton_ui.werewolf", team_id=team_id))

        game = find_current_game()
        players = (
            WerewolfPlayer.query.filter_by(game_id=game.id).all()
            if game
            else []
        )
        player_member_ids = [player.member_id for player in players]
        player_names = {
            entry.id: entry.name
            for entry in Member.query.filter(
                Member.workspace_id == team_id,
                Member.id.in_(player_member_ids),
            ).all()
        } if players else {}
        current_player = next(
            (player for player in players if player.user_id == user_id),
            None,
        )
        result_view = game is not None and game.status == "finished"
        vote_counts = Counter(
            player.vote_user_id
            for player in players
            if player.vote_user_id is not None
        )
        top_votes = max(vote_counts.values(), default=0)
        eliminated_ids = (
            {
                target_id
                for target_id, count in vote_counts.items()
                if count == top_votes
            }
            if result_view and top_votes and sum(
                1 for count in vote_counts.values() if count == top_votes
            ) == 1
            else set()
        )
        public_players = [
            {
                "user_id": player.user_id,
                "name": player_names.get(player.member_id, "チームメンバー"),
                "has_voted": player.vote_user_id is not None,
                "role": WEREWOLF_ROLES.get(player.role) if result_view else None,
                "votes_received": vote_counts.get(player.user_id, 0),
                "eliminated": player.user_id in eliminated_ids,
            }
            for player in players
        ]
        is_host = bool(
            game
            and (
                game.created_by == user_id
                or member.role == "チームリーダー"
            )
        )
        return render_template(
            "werewolf_workspace.html",
            team_id=team_id,
            game=game,
            players=public_players,
            current_player=current_player,
            current_role=(
                WEREWOLF_ROLES.get(current_player.role)
                if current_player and not result_view
                else None
            ),
            is_host=is_host,
            can_join=bool(
                game
                and game.status == "lobby"
                and not current_player
                and len(players) < 8
            ),
            can_start=bool(
                game
                and game.status == "lobby"
                and is_host
                and len(players) >= 3
            ),
            votes_submitted=sum(player.vote_user_id is not None for player in players),
            winner_label=(
                "村人チーム"
                if game and game.winner == "villagers"
                else "人狼チーム"
                if game and game.winner == "werewolves"
                else None
            ),
            werewolf_csrf_token=generate_csrf(),
        )

    app.register_blueprint(workspace_bp)
    for blueprint in (state_bp, items_bp, team_bp, meeting_bp, hints_bp):
        app.register_blueprint(blueprint)
    _ensure_workspace_columns(app)

    @app.before_request
    def require_baton_team_membership():
        if not _is_baton_request():
            return None

        is_page = request.endpoint in {
            "baton_ui.workspace",
            "baton_ui.health",
            "baton_ui.icebreaker",
            "baton_ui.games",
            "baton_ui.quiz",
            "baton_ui.werewolf",
        }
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
                csrf_token = request.headers.get("X-CSRFToken") or request.form.get(
                    "csrf_token"
                )
                validate_csrf(csrf_token)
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
