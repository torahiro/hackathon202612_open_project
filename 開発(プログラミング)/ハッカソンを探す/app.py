import os
import re
import secrets
import sqlite3
import hmac
import threading
import time as time_module
from datetime import date, datetime, time, timezone
from functools import wraps
from pathlib import Path

import pyotp
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from flask_wtf import FlaskForm
from werkzeug.security import check_password_hash, generate_password_hash
from flask import Flask, render_template, request, redirect, url_for, flash
from wtforms import (
    BooleanField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    ValidationError,
    URL,
)


def validate_email_address(field):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", field.data or ""):
        raise ValidationError("有効なメールアドレスを入力してください。")


def validate_iso_date(form, field):
    try:
        date.fromisoformat(field.data)
    except (TypeError, ValueError):
        raise ValidationError("日付を正しく入力してください。")


def validate_time(form, field):
    try:
        time.fromisoformat(field.data)
    except (TypeError, ValueError):
        raise ValidationError("時刻を正しく入力してください。")


def validate_optional_datetime(form, field):
    if not field.data:
        return
    try:
        datetime.fromisoformat(field.data)
    except (TypeError, ValueError):
        raise ValidationError("締切日時を正しく入力してください。")


class RegistrationForm(FlaskForm):
    name = StringField("表示名", validators=[DataRequired(), Length(max=100)])
    email = StringField("メールアドレス", validators=[DataRequired(), Length(max=255)])
    password = PasswordField(
        "パスワード",
        validators=[DataRequired(), Length(min=8, max=128)],
    )
    password_confirm = PasswordField(
        "パスワード（確認）",
        validators=[DataRequired(), EqualTo("password", message="パスワードが一致しません。")],
    )
    bio = TextAreaField("自己紹介", validators=[Optional(), Length(max=5000)])
    skills = StringField("スキル", validators=[Optional(), Length(max=1000)])
    github_url = StringField("GitHub URL", validators=[Optional(), Length(max=255), URL()])
    portfolio_url = StringField(
        "ポートフォリオURL",
        validators=[Optional(), Length(max=255), URL()],
    )
    submit = SubmitField("登録")

    def validate_email(self, field):
        validate_email_address(field)


class LoginForm(FlaskForm):
    email = StringField("メールアドレス", validators=[DataRequired(), Length(max=255)])
    password = PasswordField("パスワード", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("ログイン")

    def validate_email(self, field):
        validate_email_address(field)


class VerificationForm(FlaskForm):
    code = StringField(
        "認証コードまたはリカバリーコード",
        validators=[DataRequired(), Length(min=6, max=32)],
    )
    submit = SubmitField("確認")


class ProfileForm(FlaskForm):
    name = StringField("表示名", validators=[DataRequired(), Length(max=100)])
    bio = TextAreaField("自己紹介", validators=[Optional(), Length(max=5000)])
    skills = StringField("スキル", validators=[Optional(), Length(max=1000)])
    github_url = StringField("GitHub URL", validators=[Optional(), Length(max=255), URL()])
    portfolio_url = StringField(
        "ポートフォリオURL",
        validators=[Optional(), Length(max=255), URL()],
    )
    submit = SubmitField("プロフィールを保存")


class TOTPResetForm(FlaskForm):
    password = PasswordField("現在のパスワード", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("認証アプリを再設定")


class EntryForm(FlaskForm):
    entry_category = SelectField(
        "申込区分",
        choices=[("individual", "個人"), ("team", "チーム")],
        validators=[DataRequired()],
    )
    team_id = SelectField(
        "申込チーム",
        coerce=int,
        choices=[(0, "チームを選択")],
        default=0,
    )
    motivation = TextAreaField("意気込み", validators=[Optional(), Length(max=2000)])
    submit = SubmitField("エントリーする")


class TeamCreateForm(FlaskForm):
    event_key = SelectField(
        "参加する大会",
        choices=[("", "大会を選択")],
        validators=[DataRequired()],
    )
    name = StringField("チーム名", validators=[DataRequired(), Length(max=100)])
    description = TextAreaField("チームの紹介", validators=[Optional(), Length(max=2000)])
    is_recruiting = BooleanField("メンバーを募集する", default=True)
    recruiting_role = StringField("募集する役割", validators=[Optional(), Length(max=100)])
    submit = SubmitField("チームを作成")


class TeamJoinForm(FlaskForm):
    invite_code = StringField("招待コード", validators=[DataRequired(), Length(max=50)])
    submit = SubmitField("コードで参加")


class TeamSettingsForm(FlaskForm):
    is_recruiting = BooleanField("メンバーを募集する")
    recruiting_role = StringField("募集する役割", validators=[Optional(), Length(max=100)])
    submit = SubmitField("募集設定を保存")


class MemberPartForm(FlaskForm):
    part = StringField("担当", validators=[Optional(), Length(max=50)])
    submit = SubmitField("担当を更新")


class MemberRoleForm(FlaskForm):
    role = SelectField(
        "チーム内の役割",
        choices=[("leader", "リーダー"), ("member", "メンバー")],
        validators=[DataRequired()],
    )
    submit = SubmitField("役割を変更")


class ActionForm(FlaskForm):
    submit = SubmitField("送信")


class ConfirmDeleteForm(FlaskForm):
    title = StringField("削除する大会名", validators=[DataRequired(), Length(max=200)])
    submit = SubmitField("大会を削除")


class TaikaiForm(FlaskForm):
    title = StringField("大会名", validators=[DataRequired(), Length(max=200)])
    hizuke = StringField(
        "開始日",
        validators=[DataRequired(), validate_iso_date],
        render_kw={"type": "date"},
    )
    zikann = StringField(
        "開始時刻",
        validators=[DataRequired(), validate_time],
        render_kw={"type": "time"},
    )
    demoday = StringField(
        "発表日",
        validators=[DataRequired(), validate_iso_date],
        render_kw={"type": "date"},
    )
    event_format = SelectField(
        "開催形式",
        choices=[
            ("", "未設定"),
            ("online", "オンライン"),
            ("offline", "オフライン"),
            ("hybrid", "ハイブリッド"),
        ],
        validators=[Optional()],
    )
    theme = StringField("テーマ", validators=[Optional(), Length(max=200)])
    technologies = StringField("使用技術", validators=[Optional(), Length(max=500)])
    has_prize = BooleanField("賞金・賞品・特典あり")
    submission_deadline = StringField(
        "成果物提出締切",
        validators=[Optional(), validate_optional_datetime],
        render_kw={"type": "datetime-local"},
    )
    is_published = BooleanField("大会を公開する")
    syou = TextAreaField("賞・特典の概要", validators=[DataRequired(), Length(max=5000)])
    taikai_ruuru = TextAreaField("ルール・参加条件", validators=[DataRequired(), Length(max=10000)])
    gaiyou = TextAreaField("大会概要", validators=[DataRequired(), Length(max=10000)])
    submit = SubmitField("保存")

    def validate_demoday(self, field):
        try:
            if date.fromisoformat(field.data) < date.fromisoformat(self.hizuke.data):
                raise ValidationError("発表日は開始日以降の日付にしてください。")
        except (TypeError, ValueError):
            return

    def validate_submission_deadline(self, field):
        if not field.data:
            return
        try:
            deadline = datetime.fromisoformat(field.data)
            starts_at = datetime.combine(
                date.fromisoformat(self.hizuke.data),
                time.fromisoformat(self.zikann.data),
            )
        except (TypeError, ValueError):
            return
        if deadline < starts_at:
            raise ValidationError("提出締切は大会開始時刻以降にしてください。")


class ExternalEventForm(FlaskForm):
    title = StringField("大会名", validators=[DataRequired(), Length(max=200)])
    external_url = StringField(
        "公式ページURL",
        validators=[Optional(), Length(max=500), URL()],
    )
    hizuke = StringField(
        "開始日",
        validators=[DataRequired(), validate_iso_date],
        render_kw={"type": "date"},
    )
    zikann = StringField(
        "開始時刻",
        validators=[Optional(), validate_time],
        render_kw={"type": "time"},
    )
    demoday = StringField(
        "発表日",
        validators=[Optional(), validate_iso_date],
        render_kw={"type": "date"},
    )
    event_format = SelectField(
        "開催形式",
        choices=[
            ("", "未設定"),
            ("online", "オンライン"),
            ("offline", "オフライン"),
            ("hybrid", "ハイブリッド"),
        ],
        validators=[Optional()],
    )
    theme = StringField("テーマ", validators=[Optional(), Length(max=200)])
    technologies = StringField("使用技術", validators=[Optional(), Length(max=500)])
    has_prize = BooleanField("賞金・賞品・特典あり")
    syou = TextAreaField("賞・特典", validators=[Optional(), Length(max=5000)])
    taikai_ruuru = TextAreaField("ルール・参加条件", validators=[Optional(), Length(max=10000)])
    gaiyou = TextAreaField("大会概要", validators=[DataRequired(), Length(max=10000)])
    submit = SubmitField("保存")


class PrizeForm(FlaskForm):
    title = StringField("賞の名前", validators=[DataRequired(), Length(max=100)])
    prize_type = SelectField(
        "賞の種類",
        choices=[("cash", "賞金"), ("gift", "ギフト券"), ("perk", "特典")],
        validators=[DataRequired()],
    )
    amount = IntegerField("金額・数量", validators=[Optional(), NumberRange(min=0)])
    reward_detail = TextAreaField("賞品の詳細", validators=[Optional(), Length(max=2000)])
    winner_count = IntegerField(
        "受賞数",
        validators=[DataRequired(), NumberRange(min=1, max=100)],
        default=1,
    )
    submit = SubmitField("賞を追加")


class JudgeForm(FlaskForm):
    email = StringField("審査員のメールアドレス", validators=[DataRequired(), Length(max=255)])
    submit = SubmitField("審査員を追加")

    def validate_email(self, field):
        validate_email_address(field)


class EntryStatusForm(FlaskForm):
    status = SelectField(
        "受付状況",
        choices=[
            ("applied", "申込済"),
            ("approved", "承認"),
            ("waitlist", "キャンセル待ち"),
            ("canceled", "取消"),
        ],
        validators=[DataRequired()],
    )
    submit = SubmitField("更新")


class SubmissionForm(FlaskForm):
    product_title = StringField("作品名", validators=[DataRequired(), Length(max=200)])
    summary = TextAreaField("作品の概要", validators=[DataRequired(), Length(max=10000)])
    repo_url = StringField("ソースコードURL", validators=[Optional(), Length(max=500), URL()])
    demo_url = StringField("デモURL", validators=[Optional(), Length(max=500), URL()])
    slide_url = StringField("発表スライドURL", validators=[Optional(), Length(max=500), URL()])
    video_url = StringField("紹介動画URL", validators=[Optional(), Length(max=500), URL()])
    publish_publicly = BooleanField("継続開発作品一覧で公開する")
    submit = SubmitField("提出する")


class SubmissionPublicationForm(FlaskForm):
    publish_publicly = BooleanField("継続開発作品一覧で公開する")
    submit = SubmitField("公開設定を保存")


class AwardForm(FlaskForm):
    prize_id = SelectField(
        "賞",
        coerce=int,
        choices=[(0, "賞を選択")],
        validators=[DataRequired()],
    )
    submission_id = SelectField(
        "受賞作品",
        coerce=int,
        choices=[(0, "作品を選択")],
        validators=[DataRequired()],
    )
    comment = TextAreaField("審査コメント", validators=[Optional(), Length(max=3000)])
    submit = SubmitField("受賞を登録")


app = Flask(__name__, template_folder="templates")


def _persistent_secret_key():
    configured = os.environ.get("SECRET_KEY")
    if configured:
        return configured
    secret_path = Path(app.instance_path) / ".flask-secret-key"
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        secret_path.touch(mode=0o600, exist_ok=True)
        if secret_path.stat().st_size == 0:
            secret_path.write_text(os.urandom(32).hex(), encoding="utf-8")
            secret_path.chmod(0o600)
        return secret_path.read_text(encoding="utf-8").strip()
    except OSError:
        return os.urandom(32).hex()


app.config["SECRET_KEY"] = _persistent_secret_key()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("SESSION_COOKIE_SECURE", "0").lower() in ("1", "true", "yes", "on")
app.config["WTF_CSRF_TIME_LIMIT"] = int(os.environ.get("WTF_CSRF_TIME_LIMIT", "3600"))
AUTH_VERSION = "totp-v1"
app.config["DATABASE"] = os.environ.get(
    "DATABASE_PATH",
    str(Path(app.root_path) / "users.db"),
)


_auth_attempts = {}
_auth_attempts_lock = threading.Lock()
AUTH_ATTEMPT_LIMIT = 5
AUTH_ATTEMPT_WINDOW_SECONDS = 15 * 60


def _auth_attempt_allowed(key):
    now = time_module.monotonic()
    cutoff = now - AUTH_ATTEMPT_WINDOW_SECONDS
    with _auth_attempts_lock:
        attempts = [timestamp for timestamp in _auth_attempts.get(key, []) if timestamp > cutoff]
        _auth_attempts[key] = attempts
        return len(attempts) < AUTH_ATTEMPT_LIMIT


def _record_auth_attempt(key):
    now = time_module.monotonic()
    cutoff = now - AUTH_ATTEMPT_WINDOW_SECONDS
    with _auth_attempts_lock:
        attempts = [timestamp for timestamp in _auth_attempts.get(key, []) if timestamp > cutoff]
        attempts.append(now)
        _auth_attempts[key] = attempts


def _clear_auth_attempt(key):
    with _auth_attempts_lock:
        _auth_attempts.pop(key, None)


def get_db():
    if "db" not in g:
        database_path = Path(app.config["DATABASE"])
        database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        g.db = connection
    return g.db


def initialize_database():
    database_path = Path(app.config["DATABASE"])
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with app.open_resource("database/schema.sql") as schema_file:
        get_db().executescript(schema_file.read().decode("utf-8"))
    user_columns = {
        row["name"] for row in get_db().execute("PRAGMA table_info(users)")
    }
    user_migrations = {
        "role": "ALTER TABLE users ADD COLUMN role VARCHAR(30) NOT NULL DEFAULT 'participant'",
        "totp_secret": "ALTER TABLE users ADD COLUMN totp_secret TEXT",
        "totp_enabled": "ALTER TABLE users ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 0",
        "totp_last_counter": "ALTER TABLE users ADD COLUMN totp_last_counter INTEGER",
    }
    for column, migration in user_migrations.items():
        if column not in user_columns:
            get_db().execute(migration)
    taikai_columns = {
        row["name"] for row in get_db().execute("PRAGMA table_info(Taikai)")
    }
    taikai_migrations = {
        "submission_deadline": "ALTER TABLE Taikai ADD COLUMN submission_deadline TEXT",
        "is_published": (
            "ALTER TABLE Taikai ADD COLUMN is_published INTEGER NOT NULL DEFAULT 1"
        ),
        "event_format": "ALTER TABLE Taikai ADD COLUMN event_format TEXT",
        "theme": "ALTER TABLE Taikai ADD COLUMN theme TEXT",
        "technologies": "ALTER TABLE Taikai ADD COLUMN technologies TEXT",
        "has_prize": "ALTER TABLE Taikai ADD COLUMN has_prize INTEGER NOT NULL DEFAULT 0",
    }
    for column, migration in taikai_migrations.items():
        if column not in taikai_columns:
            get_db().execute(migration)
    external_columns = {
        row["name"] for row in get_db().execute("PRAGMA table_info(Taikaikizon)")
    }
    external_migrations = {
        "created_by": (
            "ALTER TABLE Taikaikizon "
            "ADD COLUMN created_by INTEGER REFERENCES users(id) ON DELETE SET NULL"
        ),
        "event_format": "ALTER TABLE Taikaikizon ADD COLUMN event_format TEXT",
        "theme": "ALTER TABLE Taikaikizon ADD COLUMN theme TEXT",
        "technologies": "ALTER TABLE Taikaikizon ADD COLUMN technologies TEXT",
        "has_prize": (
            "ALTER TABLE Taikaikizon ADD COLUMN has_prize INTEGER NOT NULL DEFAULT 0"
        ),
    }
    for column, migration in external_migrations.items():
        if column not in external_columns:
            get_db().execute(migration)
    submission_columns = {
        row["name"] for row in get_db().execute("PRAGMA table_info(submissions)")
    }
    if "is_public" not in submission_columns:
        get_db().execute(
            "ALTER TABLE submissions ADD COLUMN is_public INTEGER NOT NULL DEFAULT 0"
        )
    get_db().commit()


@app.teardown_appcontext
def close_db(error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if (
            not session.get("user_id")
            or session.get("auth_version") != AUTH_VERSION
        ):
            session.clear()
            flash("この操作にはログインが必要です。", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


def current_user_is_admin():
    if not session.get("user_id"):
        return False
    user = get_db().execute(
        "SELECT role FROM users WHERE id = ?",
        (session["user_id"],),
    ).fetchone()
    return bool(user and user["role"] == "admin")


@app.context_processor
def inject_user_context():
    user = None
    if session.get("user_id"):
        user = get_db().execute(
            "SELECT id, name, email, role FROM users WHERE id = ?",
            (session["user_id"],),
        ).fetchone()
    return {
        "current_user": user,
        "is_admin": bool(user and user["role"] == "admin"),
        "logout_form": ActionForm(),
    }


def team_event_choices():
    choices = [("", "大会を選択")]
    internal_events = get_db().execute(
        """
        SELECT id, title FROM Taikai
        WHERE is_published = 1 OR organizer_id = ? OR ? = 1
        ORDER BY hizuke, title
        """,
        (session.get("user_id"), int(current_user_is_admin())),
    ).fetchall()
    external_events = get_db().execute(
        "SELECT id, title FROM Taikaikizon ORDER BY hizuke, title"
    ).fetchall()
    choices.extend(
        (f"internal:{event['id']}", f"主催大会：{event['title']}")
        for event in internal_events
    )
    choices.extend(
        (f"external:{event['id']}", f"外部大会：{event['title']}")
        for event in external_events
    )
    return choices


def require_team_leader(team_id):
    team = get_db().execute(
        "SELECT id FROM teams WHERE id = ?",
        (team_id,),
    ).fetchone()
    if team is None:
        abort(404)
    leader = get_db().execute(
        """
        SELECT 1 FROM team_members
        WHERE team_id = ? AND user_id = ? AND role = 'leader' AND status = 'joined'
        """,
        (team_id, session["user_id"]),
    ).fetchone()
    if leader is None:
        abort(403)
    return team


def require_taikai_owner(event_id):
    event = get_db().execute(
        "SELECT id, organizer_id FROM Taikai WHERE id = ?",
        (event_id,),
    ).fetchone()
    if event is None:
        abort(404)
    if event["organizer_id"] != session.get("user_id") and not current_user_is_admin():
        abort(403)
    return event


def require_taikai_review_access(event_id):
    event = get_db().execute(
        "SELECT id, organizer_id FROM Taikai WHERE id = ?",
        (event_id,),
    ).fetchone()
    if event is None:
        abort(404)
    if event["organizer_id"] == session.get("user_id") or current_user_is_admin():
        return event
    assigned = get_db().execute(
        "SELECT 1 FROM taikai_judges WHERE taikai_id = ? AND user_id = ?",
        (event_id, session["user_id"]),
    ).fetchone()
    if assigned is None:
        abort(403)
    return event


def require_external_owner(event_id):
    event = get_db().execute(
        "SELECT id, created_by FROM Taikaikizon WHERE id = ?",
        (event_id,),
    ).fetchone()
    if event is None:
        abort(404)
    if event["created_by"] != session.get("user_id") and not current_user_is_admin():
        abort(403)
    return event


def issue_recovery_codes(user_id):
    codes = [secrets.token_hex(5).upper() for _ in range(10)]
    connection = get_db()
    connection.execute("DELETE FROM totp_recovery_codes WHERE user_id = ?", (user_id,))
    connection.executemany(
        "INSERT INTO totp_recovery_codes (user_id, code_hash) VALUES (?, ?)",
        [
            (user_id, generate_password_hash(code))
            for code in codes
        ],
    )
    connection.commit()
    return codes


def verify_two_factor_code(user_id, secret, submitted_code):
    normalized_code = submitted_code.strip().upper()
    if re.fullmatch(r"\d{6}", normalized_code):
        totp = pyotp.TOTP(secret)
        current_counter = totp.timecode(datetime.now(timezone.utc))
        last_counter = get_db().execute(
            "SELECT totp_last_counter FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()["totp_last_counter"]
        for counter in range(current_counter - 1, current_counter + 2):
            if counter <= (last_counter if last_counter is not None else -1):
                continue
            if not hmac.compare_digest(totp.generate_otp(counter), normalized_code):
                continue
            cursor = get_db().execute(
                """
                UPDATE users SET totp_last_counter = ?
                WHERE id = ? AND (totp_last_counter IS NULL OR totp_last_counter < ?)
                """,
                (counter, user_id, counter),
            )
            if cursor.rowcount:
                get_db().commit()
                return True
            return False

    recovery_codes = get_db().execute(
        """
        SELECT id, code_hash FROM totp_recovery_codes
        WHERE user_id = ? AND used_at IS NULL
        """,
        (user_id,),
    ).fetchall()
    for recovery_code in recovery_codes:
        if not check_password_hash(recovery_code["code_hash"], normalized_code):
            continue
        cursor = get_db().execute(
            """
            UPDATE totp_recovery_codes SET used_at = CURRENT_TIMESTAMP
            WHERE id = ? AND used_at IS NULL
            """,
            (recovery_code["id"],),
        )
        if cursor.rowcount:
            get_db().commit()
            return True
    return False


def complete_login(user_id):
    session.clear()
    session["user_id"] = user_id
    session["auth_version"] = AUTH_VERSION


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


@app.get("/")
def index():
    query = request.args.get("q", "").strip()[:100]
    event_type = request.args.get("type", "all")
    if event_type not in {"all", "internal", "external"}:
        abort(400)

    event_format = request.args.get("format", "")
    if event_format not in {"", "online", "offline", "hybrid"}:
        abort(400)
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    try:
        if date_from:
            date_from = date.fromisoformat(date_from).isoformat()
        if date_to:
            date_to = date.fromisoformat(date_to).isoformat()
    except ValueError:
        abort(400)
    if date_from and date_to and date_from > date_to:
        abort(400)
    theme = request.args.get("theme", "").strip()[:100]
    technology = request.args.get("technology", "").strip()[:100]
    prize_filter = request.args.get("prize", "all")
    if prize_filter not in {"all", "yes", "no"}:
        abort(400)

    common_conditions = []
    common_params = []
    if event_format:
        common_conditions.append("event_format = ?")
        common_params.append(event_format)
    if date_from:
        common_conditions.append("hizuke >= ?")
        common_params.append(date_from)
    if date_to:
        common_conditions.append("hizuke <= ?")
        common_params.append(date_to)
    if theme:
        common_conditions.append("theme LIKE ?")
        common_params.append(f"%{theme}%")
    if technology:
        common_conditions.append("technologies LIKE ?")
        common_params.append(f"%{technology}%")

    search = f"%{query}%"
    events = []
    if event_type in {"all", "internal"}:
        internal_conditions = list(common_conditions)
        internal_params = list(common_params)
        if prize_filter != "all":
            prize_condition = (
                "has_prize = 1 OR EXISTS ("
                "SELECT 1 FROM hackathon_prizes "
                "WHERE hackathon_prizes.taikai_id = Taikai.id)"
            )
            internal_conditions.append(
                f"({prize_condition})"
                if prize_filter == "yes"
                else f"NOT ({prize_condition})"
            )
        filters_sql = (
            " AND " + " AND ".join(internal_conditions)
            if internal_conditions
            else ""
        )
        rows = get_db().execute(
            f"""
            SELECT id, title, hizuke, zikann, demoday, syou, gaiyou,
                   event_format, theme, technologies, organizer_id,
                   (SELECT name FROM users WHERE users.id = Taikai.organizer_id) AS organizer_name,
                   CASE
                       WHEN has_prize = 1 OR EXISTS (
                           SELECT 1 FROM hackathon_prizes
                           WHERE hackathon_prizes.taikai_id = Taikai.id
                       ) THEN 1 ELSE 0
                   END AS has_prize
            FROM Taikai
            WHERE is_published = 1 AND (title LIKE ? OR gaiyou LIKE ?){filters_sql}
            """,
            (search, search, *internal_params),
        ).fetchall()
        events.extend({**dict(row), "event_type": "internal"} for row in rows)

    if event_type in {"all", "external"}:
        external_conditions = list(common_conditions)
        external_params = list(common_params)
        if prize_filter != "all":
            external_conditions.append(
                "has_prize = 1" if prize_filter == "yes" else "has_prize = 0"
            )
        filters_sql = (
            " AND " + " AND ".join(external_conditions)
            if external_conditions
            else ""
        )
        rows = get_db().execute(
            f"""
            SELECT id, title, external_url, hizuke, zikann, demoday, syou, gaiyou,
                   event_format, theme, technologies, has_prize
            FROM Taikaikizon
            WHERE (title LIKE ? OR gaiyou LIKE ?){filters_sql}
            """,
            (search, search, *external_params),
        ).fetchall()
        events.extend({**dict(row), "event_type": "external"} for row in rows)

    events.sort(key=lambda event: (event["hizuke"], event["title"]))
    return render_template(
        "index.html",
        events=events,
        query=query,
        event_type=event_type,
        filters={
            "event_format": event_format,
            "date_from": date_from,
            "date_to": date_to,
            "theme": theme,
            "technology": technology,
            "prize": prize_filter,
        },
    )


@app.get("/guide")
def user_guide():
    return render_template("guide.html")


def _public_project_rows(submission_id=None):
    submission_filter = "AND submissions.id = ?" if submission_id is not None else ""
    params = (submission_id,) if submission_id is not None else ()
    return get_db().execute(
        f"""
        SELECT submissions.id, submissions.product_title, submissions.summary,
               submissions.repo_url, submissions.demo_url, submissions.slide_url,
               submissions.video_url, submissions.submitted_at,
               Taikai.title AS event_title,
               CASE
                   WHEN entries.team_id IS NOT NULL THEN teams.name
                   ELSE '個人参加'
               END AS entrant_name,
               COALESCE(GROUP_CONCAT(hackathon_prizes.title, '、'), '') AS awards
        FROM submissions
        JOIN entries ON entries.id = submissions.entry_id
        JOIN Taikai ON Taikai.id = submissions.taikai_id
        LEFT JOIN teams ON teams.id = entries.team_id
        LEFT JOIN prize_winners ON prize_winners.submission_id = submissions.id
        LEFT JOIN hackathon_prizes ON hackathon_prizes.id = prize_winners.prize_id
        WHERE submissions.is_public = 1
          AND entries.status = 'approved'
          AND Taikai.is_published = 1
          {submission_filter}
        GROUP BY submissions.id
        ORDER BY submissions.submitted_at DESC, submissions.id DESC
        """,
        params,
    )


@app.get("/projects")
def public_project_gallery():
    projects = _public_project_rows().fetchall()
    return render_template("projects.html", projects=projects)


@app.get("/projects/<int:submission_id>")
def public_project_detail(submission_id):
    project = _public_project_rows(submission_id).fetchone()
    if project is None:
        abort(404)
    return render_template("project_detail.html", project=project)


@app.get("/hackathons/<event_type>/<int:event_id>")
def hackathon_detail(event_type, event_id):
    if event_type == "internal":
        row = get_db().execute(
            """
            SELECT id, organizer_id, title, hizuke, zikann, demoday, syou,
                   taikai_ruuru, gaiyou, submission_deadline, is_published,
                   event_format, theme, technologies, has_prize
            FROM Taikai WHERE id = ?
            """,
            (event_id,),
        ).fetchone()
        if row is None:
            abort(404)
        event = dict(row)
        if not event["is_published"]:
            user_id = session.get("user_id")
            is_judge = bool(
                user_id
                and get_db().execute(
                    "SELECT 1 FROM taikai_judges WHERE taikai_id = ? AND user_id = ?",
                    (event_id, user_id),
                ).fetchone()
            )
            if (
                event["organizer_id"] != user_id
                and not current_user_is_admin()
                and not is_judge
            ):
                abort(404)
        prizes = get_db().execute(
            """
            SELECT title, prize_type, amount, reward_detail, winner_count
            FROM hackathon_prizes
            WHERE taikai_id = ?
            ORDER BY display_order, id
            """,
            (event_id,),
        ).fetchall()
        winners = get_db().execute(
            """
            SELECT hackathon_prizes.title AS prize_title,
                   submissions.product_title,
                   submissions.summary,
                   prize_winners.comment,
                   COALESCE(teams.name, users.name, '参加者') AS entrant_name
            FROM prize_winners
            JOIN hackathon_prizes ON hackathon_prizes.id = prize_winners.prize_id
            JOIN submissions ON submissions.id = prize_winners.submission_id
            JOIN entries ON entries.id = submissions.entry_id
            LEFT JOIN teams ON teams.id = entries.team_id
            LEFT JOIN users ON users.id = entries.user_id
            WHERE submissions.taikai_id = ?
            ORDER BY prize_winners.awarded_at, prize_winners.id
            """,
            (event_id,),
        ).fetchall()
        teams = []
        approved_entries = []
        if session.get("user_id"):
            teams = get_db().execute(
                """
                SELECT teams.id, teams.name
                FROM teams
                JOIN team_members ON team_members.team_id = teams.id
                WHERE teams.taikai_id = ?
                  AND team_members.user_id = ? AND team_members.status = 'joined'
                ORDER BY teams.name
                """,
                (event_id, session["user_id"]),
            ).fetchall()
            approved_entries = get_db().execute(
                """
                SELECT entries.id, entries.entry_category
                FROM entries
                WHERE entries.taikai_id = ? AND entries.status = 'approved'
                  AND (
                      entries.user_id = ?
                      OR entries.team_id IN (
                          SELECT team_id FROM team_members
                          WHERE user_id = ? AND status = 'joined'
                      )
                  )
                ORDER BY entries.id
                """,
                (event_id, session["user_id"], session["user_id"]),
            ).fetchall()
        entry_form = EntryForm()
        entry_form.team_id.choices = [(0, "チームを選択")] + [
            (team["id"], team["name"]) for team in teams
        ]
        organizer = get_db().execute(
            "SELECT id, name, skills FROM users WHERE id = ?",
            (event["organizer_id"],),
        ).fetchone()
        return render_template(
            "hackathon_detail.html",
            event=event,
            organizer=organizer,
            event_type=event_type,
            prizes=prizes,
            winners=winners,
            entry_form=entry_form,
            approved_entries=approved_entries,
            is_organizer=bool(
                session.get("user_id")
                and (
                    event["organizer_id"] == session["user_id"]
                    or current_user_is_admin()
                )
            ),
        )

    if event_type == "external":
        row = get_db().execute(
            """
            SELECT id, created_by, title, external_url, hizuke, zikann, demoday,
                   syou, taikai_ruuru, gaiyou, event_format, theme, technologies,
                   has_prize
            FROM Taikaikizon WHERE id = ?
            """,
            (event_id,),
        ).fetchone()
        if row is None:
            abort(404)
        return render_template(
            "hackathon_detail.html",
            event=dict(row),
            organizer=None,
            event_type=event_type,
            prizes=[],
            entry_form=None,
            is_organizer=bool(
                session.get("user_id")
                and (
                    row["created_by"] == session["user_id"]
                    or current_user_is_admin()
                )
            ),
            delete_form=ConfirmDeleteForm(),
        )

    abort(404)


@app.get("/teams")
def team_list():
    query = request.args.get("q", "").strip()[:100]
    event_type = request.args.get("type", "all")
    if event_type not in {"all", "internal", "external"}:
        abort(400)
    search = f"%{query}%"
    user_id = session.get("user_id", -1)
    teams = []
    my_teams = []

    if user_id != -1:
        my_teams.extend(
            get_db().execute(
                """
                SELECT teams.id, teams.name, Taikai.title AS event_title,
                       'internal' AS event_type, team_members.role AS member_role
                FROM team_members
                JOIN teams ON teams.id = team_members.team_id
                JOIN Taikai ON Taikai.id = teams.taikai_id
                WHERE team_members.user_id = ? AND team_members.status = 'joined'
                """,
                (user_id,),
            ).fetchall()
        )
        my_teams.extend(
            get_db().execute(
                """
                SELECT teams.id, teams.name, Taikaikizon.title AS event_title,
                       'external' AS event_type, team_members.role AS member_role
                FROM team_members
                JOIN teams ON teams.id = team_members.team_id
                JOIN Taikaikizon ON Taikaikizon.id = teams.taikaikizon_id
                WHERE team_members.user_id = ? AND team_members.status = 'joined'
                """,
                (user_id,),
            ).fetchall()
        )

    if event_type in {"all", "internal"}:
        teams.extend(
            get_db().execute(
                """
                SELECT teams.id, teams.name, teams.description, teams.recruiting_role,
                       teams.is_recruiting, Taikai.title AS event_title,
                       (SELECT users.id FROM team_members AS leader
                        JOIN users ON users.id = leader.user_id
                        WHERE leader.team_id = teams.id AND leader.role = 'leader'
                          AND leader.status = 'joined' LIMIT 1) AS leader_id,
                       (SELECT users.name FROM team_members AS leader
                        JOIN users ON users.id = leader.user_id
                        WHERE leader.team_id = teams.id AND leader.role = 'leader'
                          AND leader.status = 'joined' LIMIT 1) AS leader_name,
                       'internal' AS event_type, team_members.status AS member_status
                FROM teams
                JOIN Taikai ON Taikai.id = teams.taikai_id
                LEFT JOIN team_members
                  ON team_members.team_id = teams.id AND team_members.user_id = ?
                WHERE (teams.is_recruiting = 1 OR team_members.user_id IS NOT NULL)
                  AND (
                      Taikai.is_published = 1
                      OR Taikai.organizer_id = ?
                      OR ? = 1
                  )
                  AND (teams.name LIKE ? OR teams.recruiting_role LIKE ? OR Taikai.title LIKE ?)
                """,
                (user_id, session.get("user_id"), int(current_user_is_admin()), search, search, search),
            ).fetchall()
        )

    if event_type in {"all", "external"}:
        teams.extend(
            get_db().execute(
                """
                SELECT teams.id, teams.name, teams.description, teams.recruiting_role,
                       teams.is_recruiting, Taikaikizon.title AS event_title,
                       (SELECT users.id FROM team_members AS leader
                        JOIN users ON users.id = leader.user_id
                        WHERE leader.team_id = teams.id AND leader.role = 'leader'
                          AND leader.status = 'joined' LIMIT 1) AS leader_id,
                       (SELECT users.name FROM team_members AS leader
                        JOIN users ON users.id = leader.user_id
                        WHERE leader.team_id = teams.id AND leader.role = 'leader'
                          AND leader.status = 'joined' LIMIT 1) AS leader_name,
                       'external' AS event_type, team_members.status AS member_status
                FROM teams
                JOIN Taikaikizon ON Taikaikizon.id = teams.taikaikizon_id
                LEFT JOIN team_members
                  ON team_members.team_id = teams.id AND team_members.user_id = ?
                WHERE (teams.is_recruiting = 1 OR team_members.user_id IS NOT NULL)
                  AND (
                      teams.name LIKE ?
                      OR teams.recruiting_role LIKE ?
                      OR Taikaikizon.title LIKE ?
                  )
                """,
                (user_id, search, search, search),
            ).fetchall()
        )

    return render_template(
        "teams.html",
        teams=teams,
        my_teams=my_teams,
        query=query,
        event_type=event_type,
    )


@app.route("/teams/create", methods=["GET", "POST"])
@login_required
def create_team():
    form = TeamCreateForm()
    form.event_key.choices = team_event_choices()
    if form.validate_on_submit():
        event_type, raw_event_id = form.event_key.data.split(":", 1)
        event_id = int(raw_event_id)
        event_column = "taikai_id" if event_type == "internal" else "taikaikizon_id"
        invite_code = secrets.token_urlsafe(12)
        cursor = get_db().execute(
            f"""
            INSERT INTO teams
                ({event_column}, name, description, is_recruiting, recruiting_role, invite_code)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                form.name.data.strip(),
                form.description.data.strip() or None if form.description.data else None,
                int(form.is_recruiting.data),
                form.recruiting_role.data.strip() or None
                if form.recruiting_role.data
                else None,
                invite_code,
            ),
        )
        team_id = cursor.lastrowid
        get_db().execute(
            """
            INSERT INTO team_members (team_id, user_id, role, status)
            VALUES (?, ?, 'leader', 'joined')
            """,
            (team_id, session["user_id"]),
        )
        get_db().commit()
        flash("チームを作成しました。招待コードをメンバーに共有できます。", "success")
        return redirect(url_for("team_detail", team_id=team_id))
    return render_template("team_create.html", form=form)


@app.route("/teams/join", methods=["GET", "POST"])
@login_required
def join_team_by_code():
    form = TeamJoinForm()
    if form.validate_on_submit():
        team = get_db().execute(
            "SELECT id FROM teams WHERE invite_code = ?",
            (form.invite_code.data.strip(),),
        ).fetchone()
        if team is None:
            flash("招待コードが見つかりません。", "danger")
            return render_template("team_join.html", form=form)

        existing = get_db().execute(
            "SELECT status FROM team_members WHERE team_id = ? AND user_id = ?",
            (team["id"], session["user_id"]),
        ).fetchone()
        if existing and existing["status"] == "joined":
            flash("すでにこのチームに参加しています。", "info")
        elif existing:
            get_db().execute(
                """
                UPDATE team_members SET status = 'joined'
                WHERE team_id = ? AND user_id = ?
                """,
                (team["id"], session["user_id"]),
            )
            get_db().commit()
            flash("招待を受け入れ、チームに参加しました。", "success")
        else:
            get_db().execute(
                """
                INSERT INTO team_members (team_id, user_id, role, status)
                VALUES (?, ?, 'member', 'joined')
                """,
                (team["id"], session["user_id"]),
            )
            get_db().commit()
            flash("招待コードでチームに参加しました。", "success")
        return redirect(url_for("team_detail", team_id=team["id"]))
    return render_template("team_join.html", form=form)


@app.get("/teams/<int:team_id>")
def team_detail(team_id):
    team = get_db().execute(
        """
        SELECT teams.*, Taikai.title AS internal_title,
               Taikai.is_published AS internal_published,
               Taikai.organizer_id AS internal_organizer_id,
               Taikaikizon.title AS external_title
        FROM teams
        LEFT JOIN Taikai ON Taikai.id = teams.taikai_id
        LEFT JOIN Taikaikizon ON Taikaikizon.id = teams.taikaikizon_id
        WHERE teams.id = ?
        """,
        (team_id,),
    ).fetchone()
    if team is None:
        abort(404)
    user_id = session.get("user_id")
    membership = None
    if user_id:
        membership = get_db().execute(
            "SELECT role, status FROM team_members WHERE team_id = ? AND user_id = ?",
            (team_id, user_id),
        ).fetchone()
    if team["taikai_id"] and not team["internal_published"]:
        is_member = bool(membership and membership["status"] == "joined")
        if (
            not is_member
            and team["internal_organizer_id"] != user_id
            and not current_user_is_admin()
        ):
            abort(404)
    is_leader = bool(
        membership and membership["role"] == "leader" and membership["status"] == "joined"
    )
    members = get_db().execute(
        """
        SELECT team_members.user_id, team_members.role, team_members.part, users.name
        FROM team_members
        JOIN users ON users.id = team_members.user_id
        WHERE team_members.team_id = ? AND team_members.status = 'joined'
        ORDER BY CASE team_members.role WHEN 'leader' THEN 0 ELSE 1 END, users.name
        """,
        (team_id,),
    ).fetchall()
    requests = []
    if is_leader:
        requests = get_db().execute(
            """
            SELECT team_members.user_id, users.name
            FROM team_members
            JOIN users ON users.id = team_members.user_id
            WHERE team_members.team_id = ? AND team_members.status = 'requested'
            ORDER BY team_members.joined_at
            """,
            (team_id,),
        ).fetchall()
    settings_form = TeamSettingsForm(
        data={
            "is_recruiting": bool(team["is_recruiting"]),
            "recruiting_role": team["recruiting_role"] or "",
        }
    )
    action_form = ActionForm()
    part_form = MemberPartForm()
    member_role_form = MemberRoleForm()
    event_type = "internal" if team["taikai_id"] else "external"
    event_id = team["taikai_id"] or team["taikaikizon_id"]
    event_title = team["internal_title"] or team["external_title"]
    return render_template(
        "team_detail.html",
        team=team,
        members=members,
        requests=requests,
        membership=membership,
        is_leader=is_leader,
        settings_form=settings_form,
        action_form=action_form,
        part_form=part_form,
        member_role_form=member_role_form,
        event_type=event_type,
        event_id=event_id,
        event_title=event_title,
    )


@app.post("/teams/<int:team_id>/request")
@login_required
def request_team_membership(team_id):
    team = get_db().execute(
        "SELECT is_recruiting FROM teams WHERE id = ?",
        (team_id,),
    ).fetchone()
    if team is None:
        abort(404)
    form = ActionForm()
    if not form.validate_on_submit():
        flash("リクエストを送信できませんでした。", "danger")
        return redirect(url_for("team_detail", team_id=team_id))
    if not team["is_recruiting"]:
        flash("このチームは現在メンバーを募集していません。", "warning")
        return redirect(url_for("team_detail", team_id=team_id))

    existing = get_db().execute(
        "SELECT status FROM team_members WHERE team_id = ? AND user_id = ?",
        (team_id, session["user_id"]),
    ).fetchone()
    if existing:
        flash("すでに参加中、または申請済みです。", "info")
        return redirect(url_for("team_detail", team_id=team_id))

    get_db().execute(
        """
        INSERT INTO team_members (team_id, user_id, role, status)
        VALUES (?, ?, 'member', 'requested')
        """,
        (team_id, session["user_id"]),
    )
    get_db().commit()
    flash("加入申請を送信しました。リーダーの承認をお待ちください。", "success")
    return redirect(url_for("team_detail", team_id=team_id))


@app.post("/teams/<int:team_id>/settings")
@login_required
def update_team_settings(team_id):
    require_team_leader(team_id)
    form = TeamSettingsForm()
    if not form.validate_on_submit():
        flash("募集設定を保存できませんでした。", "danger")
        return redirect(url_for("team_detail", team_id=team_id))
    get_db().execute(
        """
        UPDATE teams
        SET is_recruiting = ?, recruiting_role = ?
        WHERE id = ?
        """,
        (
            int(form.is_recruiting.data),
            form.recruiting_role.data.strip() or None if form.recruiting_role.data else None,
            team_id,
        ),
    )
    get_db().commit()
    flash("募集設定を更新しました。", "success")
    return redirect(url_for("team_detail", team_id=team_id))


@app.post("/teams/<int:team_id>/requests/<int:user_id>/<decision>")
@login_required
def review_team_request(team_id, user_id, decision):
    require_team_leader(team_id)
    if decision not in {"approve", "reject"}:
        abort(404)
    form = ActionForm()
    if not form.validate_on_submit():
        flash("申請を処理できませんでした。", "danger")
        return redirect(url_for("team_detail", team_id=team_id))
    request_row = get_db().execute(
        """
        SELECT id FROM team_members
        WHERE team_id = ? AND user_id = ? AND status = 'requested'
        """,
        (team_id, user_id),
    ).fetchone()
    if request_row is None:
        abort(404)
    if decision == "approve":
        get_db().execute(
            """
            UPDATE team_members SET status = 'joined'
            WHERE team_id = ? AND user_id = ?
            """,
            (team_id, user_id),
        )
        flash("加入申請を承認しました。", "success")
    else:
        get_db().execute(
            "DELETE FROM team_members WHERE team_id = ? AND user_id = ?",
            (team_id, user_id),
        )
        flash("加入申請を却下しました。", "info")
    get_db().commit()
    return redirect(url_for("team_detail", team_id=team_id))


@app.post("/teams/<int:team_id>/members/<int:user_id>/part")
@login_required
def update_team_member_part(team_id, user_id):
    require_team_leader(team_id)
    form = MemberPartForm()
    if not form.validate_on_submit():
        flash("担当を更新できませんでした。", "danger")
        return redirect(url_for("team_detail", team_id=team_id))
    cursor = get_db().execute(
        """
        UPDATE team_members SET part = ?
        WHERE team_id = ? AND user_id = ? AND status = 'joined'
        """,
        (form.part.data.strip() or None if form.part.data else None, team_id, user_id),
    )
    if cursor.rowcount == 0:
        abort(404)
    get_db().commit()
    flash("メンバーの担当を更新しました。", "success")
    return redirect(url_for("team_detail", team_id=team_id))


@app.post("/teams/<int:team_id>/members/<int:user_id>/role")
@login_required
def update_team_member_role(team_id, user_id):
    require_team_leader(team_id)
    form = MemberRoleForm()
    if not form.validate_on_submit():
        flash("役割を変更できませんでした。", "danger")
        return redirect(url_for("team_detail", team_id=team_id))
    member = get_db().execute(
        """
        SELECT role FROM team_members
        WHERE team_id = ? AND user_id = ? AND status = 'joined'
        """,
        (team_id, user_id),
    ).fetchone()
    if member is None:
        abort(404)
    if form.role.data == "leader":
        get_db().execute(
            "UPDATE team_members SET role = 'member' WHERE team_id = ? AND role = 'leader'",
            (team_id,),
        )
        get_db().execute(
            "UPDATE team_members SET role = 'leader' WHERE team_id = ? AND user_id = ?",
            (team_id, user_id),
        )
        flash("チームリーダーを変更しました。", "success")
    elif member["role"] == "leader":
        another_leader = get_db().execute(
            """
            SELECT 1 FROM team_members
            WHERE team_id = ? AND user_id <> ? AND role = 'leader' AND status = 'joined'
            """,
            (team_id, user_id),
        ).fetchone()
        if another_leader is None:
            flash("チームにリーダーを1人以上残してください。先に別のメンバーへ引き継いでください。", "warning")
            return redirect(url_for("team_detail", team_id=team_id))
        get_db().execute(
            """
            UPDATE team_members SET role = 'member'
            WHERE team_id = ? AND user_id = ?
            """,
            (team_id, user_id),
        )
        flash("メンバーの役割を更新しました。", "success")
    get_db().commit()
    return redirect(url_for("team_detail", team_id=team_id))


@app.post("/teams/<int:team_id>/members/<int:user_id>/remove")
@login_required
def remove_team_member(team_id, user_id):
    require_team_leader(team_id)
    form = ActionForm()
    if not form.validate_on_submit():
        flash("メンバーを削除できませんでした。", "danger")
        return redirect(url_for("team_detail", team_id=team_id))
    member = get_db().execute(
        """
        SELECT role FROM team_members
        WHERE team_id = ? AND user_id = ? AND status = 'joined'
        """,
        (team_id, user_id),
    ).fetchone()
    if member is None:
        abort(404)
    if member["role"] == "leader":
        flash("リーダーを削除する前に、別のメンバーへリーダーを引き継いでください。", "warning")
        return redirect(url_for("team_detail", team_id=team_id))
    get_db().execute(
        "DELETE FROM team_members WHERE team_id = ? AND user_id = ?",
        (team_id, user_id),
    )
    get_db().commit()
    flash("チームメンバーを削除しました。", "success")
    return redirect(url_for("team_detail", team_id=team_id))


@app.post("/teams/<int:team_id>/invite-code/regenerate")
@login_required
def regenerate_team_invite_code(team_id):
    require_team_leader(team_id)
    form = ActionForm()
    if not form.validate_on_submit():
        flash("招待コードを再発行できませんでした。", "danger")
        return redirect(url_for("team_detail", team_id=team_id))
    get_db().execute(
        "UPDATE teams SET invite_code = ? WHERE id = ?",
        (secrets.token_urlsafe(12), team_id),
    )
    get_db().commit()
    flash("招待コードを再発行しました。以前のコードは無効です。", "success")
    return redirect(url_for("team_detail", team_id=team_id))


@app.get("/organizer")
@login_required
def organizer_dashboard():
    if current_user_is_admin():
        events = get_db().execute(
            "SELECT id, title, hizuke, demoday, is_published FROM Taikai ORDER BY hizuke, id"
        ).fetchall()
        external_events = get_db().execute(
            "SELECT id, title, hizuke, demoday FROM Taikaikizon ORDER BY hizuke, id"
        ).fetchall()
    else:
        events = get_db().execute(
            """
            SELECT id, title, hizuke, demoday, is_published
            FROM Taikai WHERE organizer_id = ? ORDER BY hizuke, id
            """,
            (session["user_id"],),
        ).fetchall()
        external_events = get_db().execute(
            """
            SELECT id, title, hizuke, demoday
            FROM Taikaikizon WHERE created_by = ? ORDER BY hizuke, id
            """,
            (session["user_id"],),
        ).fetchall()
    return render_template(
        "organizer_dashboard.html",
        events=events,
        external_events=external_events,
    )


@app.route("/organizer/events/new", methods=["GET", "POST"])
@login_required
def create_taikai():
    form = TaikaiForm()
    if form.validate_on_submit():
        cursor = get_db().execute(
            """
            INSERT INTO Taikai
                (organizer_id, title, hizuke, zikann, demoday, submission_deadline,
                 is_published, event_format, theme, technologies, has_prize,
                 syou, taikai_ruuru, gaiyou)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session["user_id"],
                form.title.data.strip(),
                form.hizuke.data,
                form.zikann.data,
                form.demoday.data,
                datetime.fromisoformat(form.submission_deadline.data).isoformat()
                if form.submission_deadline.data
                else None,
                int(form.is_published.data),
                form.event_format.data or None,
                form.theme.data.strip() or None if form.theme.data else None,
                form.technologies.data.strip() or None
                if form.technologies.data
                else None,
                int(form.has_prize.data),
                form.syou.data.strip(),
                form.taikai_ruuru.data.strip(),
                form.gaiyou.data.strip(),
            ),
        )
        get_db().commit()
        flash("大会を作成しました。", "success")
        return redirect(url_for("manage_taikai", event_id=cursor.lastrowid))
    return render_template("taikai_form.html", form=form, page_title="大会を作成")


@app.route("/organizer/events/<int:event_id>/edit", methods=["GET", "POST"])
@login_required
def edit_taikai(event_id):
    event = require_taikai_owner(event_id)
    if request.method == "GET":
        event = get_db().execute(
            "SELECT * FROM Taikai WHERE id = ?",
            (event_id,),
        ).fetchone()
        form = TaikaiForm(
            data={
                "title": event["title"],
                "hizuke": event["hizuke"],
                "zikann": event["zikann"],
                "demoday": event["demoday"],
                "event_format": event["event_format"] or "",
                "theme": event["theme"] or "",
                "technologies": event["technologies"] or "",
                "has_prize": bool(event["has_prize"]),
                "submission_deadline": event["submission_deadline"] or "",
                "is_published": bool(event["is_published"]),
                "syou": event["syou"],
                "taikai_ruuru": event["taikai_ruuru"],
                "gaiyou": event["gaiyou"],
            }
        )
    else:
        form = TaikaiForm()
        if form.validate_on_submit():
            get_db().execute(
                """
                UPDATE Taikai
                SET title = ?, hizuke = ?, zikann = ?, demoday = ?,
                    submission_deadline = ?, is_published = ?, event_format = ?,
                    theme = ?, technologies = ?, has_prize = ?,
                    syou = ?, taikai_ruuru = ?, gaiyou = ?
                WHERE id = ?
                """,
                (
                    form.title.data.strip(),
                    form.hizuke.data,
                    form.zikann.data,
                    form.demoday.data,
                    datetime.fromisoformat(form.submission_deadline.data).isoformat()
                    if form.submission_deadline.data
                    else None,
                    int(form.is_published.data),
                    form.event_format.data or None,
                    form.theme.data.strip() or None if form.theme.data else None,
                    form.technologies.data.strip() or None
                    if form.technologies.data
                    else None,
                    int(form.has_prize.data),
                    form.syou.data.strip(),
                    form.taikai_ruuru.data.strip(),
                    form.gaiyou.data.strip(),
                    event_id,
                ),
            )
            get_db().commit()
            flash("大会情報を更新しました。", "success")
            return redirect(url_for("manage_taikai", event_id=event_id))
    return render_template("taikai_form.html", form=form, page_title="大会情報を編集")


@app.post("/organizer/events/<int:event_id>/delete")
@login_required
def delete_taikai(event_id):
    require_taikai_owner(event_id)
    form = ConfirmDeleteForm()
    event = get_db().execute(
        "SELECT title FROM Taikai WHERE id = ?",
        (event_id,),
    ).fetchone()
    if not form.validate_on_submit():
        flash("削除するには大会名を入力してください。", "danger")
        return redirect(url_for("manage_taikai", event_id=event_id))
    if form.title.data.strip() != event["title"]:
        flash("入力した大会名が一致しません。大会は削除されていません。", "warning")
        return redirect(url_for("manage_taikai", event_id=event_id))
    get_db().execute("DELETE FROM Taikai WHERE id = ?", (event_id,))
    get_db().commit()
    flash("大会と関連データを削除しました。", "success")
    return redirect(url_for("organizer_dashboard"))


@app.route("/organizer/external/new", methods=["GET", "POST"])
@login_required
def create_external_event():
    if not current_user_is_admin():
        abort(403)
    form = ExternalEventForm()
    if form.validate_on_submit():
        cursor = get_db().execute(
            """
            INSERT INTO Taikaikizon
                (created_by, title, external_url, hizuke, zikann, demoday,
                 event_format, theme, technologies, has_prize, syou,
                 taikai_ruuru, gaiyou)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session["user_id"],
                form.title.data.strip(),
                form.external_url.data.strip() or None if form.external_url.data else None,
                form.hizuke.data,
                form.zikann.data or None,
                form.demoday.data or None,
                form.event_format.data or None,
                form.theme.data.strip() or None if form.theme.data else None,
                form.technologies.data.strip() or None
                if form.technologies.data
                else None,
                int(form.has_prize.data),
                form.syou.data.strip() or None if form.syou.data else None,
                form.taikai_ruuru.data.strip() or None
                if form.taikai_ruuru.data
                else None,
                form.gaiyou.data.strip(),
            ),
        )
        get_db().commit()
        flash("外部大会を掲載しました。", "success")
        return redirect(
            url_for("hackathon_detail", event_type="external", event_id=cursor.lastrowid)
        )
    return render_template(
        "external_event_form.html",
        form=form,
        page_title="外部大会を掲載",
    )


@app.route("/organizer/external/<int:event_id>/edit", methods=["GET", "POST"])
@login_required
def edit_external_event(event_id):
    event = require_external_owner(event_id)
    if request.method == "GET":
        event = get_db().execute(
            "SELECT * FROM Taikaikizon WHERE id = ?",
            (event_id,),
        ).fetchone()
        form = ExternalEventForm(
            data={
                "title": event["title"],
                "external_url": event["external_url"] or "",
                "hizuke": event["hizuke"],
                "zikann": event["zikann"] or "",
                "demoday": event["demoday"] or "",
                "event_format": event["event_format"] or "",
                "theme": event["theme"] or "",
                "technologies": event["technologies"] or "",
                "has_prize": bool(event["has_prize"]),
                "syou": event["syou"] or "",
                "taikai_ruuru": event["taikai_ruuru"] or "",
                "gaiyou": event["gaiyou"],
            }
        )
    else:
        form = ExternalEventForm()
        if form.validate_on_submit():
            get_db().execute(
                """
                UPDATE Taikaikizon
                SET title = ?, external_url = ?, hizuke = ?, zikann = ?, demoday = ?,
                    event_format = ?, theme = ?, technologies = ?, has_prize = ?,
                    syou = ?, taikai_ruuru = ?, gaiyou = ?
                WHERE id = ?
                """,
                (
                    form.title.data.strip(),
                    form.external_url.data.strip() or None if form.external_url.data else None,
                    form.hizuke.data,
                    form.zikann.data or None,
                    form.demoday.data or None,
                    form.event_format.data or None,
                    form.theme.data.strip() or None if form.theme.data else None,
                    form.technologies.data.strip() or None
                    if form.technologies.data
                    else None,
                    int(form.has_prize.data),
                    form.syou.data.strip() or None if form.syou.data else None,
                    form.taikai_ruuru.data.strip() or None
                    if form.taikai_ruuru.data
                    else None,
                    form.gaiyou.data.strip(),
                    event_id,
                ),
            )
            get_db().commit()
            flash("外部大会情報を更新しました。", "success")
            return redirect(
                url_for("hackathon_detail", event_type="external", event_id=event_id)
            )
    return render_template(
        "external_event_form.html",
        form=form,
        page_title="外部大会情報を編集",
        event_id=event_id,
        delete_form=ConfirmDeleteForm(),
    )


@app.post("/organizer/external/<int:event_id>/delete")
@login_required
def delete_external_event(event_id):
    require_external_owner(event_id)
    form = ConfirmDeleteForm()
    event = get_db().execute(
        "SELECT title FROM Taikaikizon WHERE id = ?",
        (event_id,),
    ).fetchone()
    if not form.validate_on_submit():
        flash("削除するには大会名を入力してください。", "danger")
        return redirect(url_for("hackathon_detail", event_type="external", event_id=event_id))
    if form.title.data.strip() != event["title"]:
        flash("入力した大会名が一致しません。大会は削除されていません。", "warning")
        return redirect(url_for("hackathon_detail", event_type="external", event_id=event_id))
    get_db().execute("DELETE FROM Taikaikizon WHERE id = ?", (event_id,))
    get_db().commit()
    flash("外部大会と関連チームを削除しました。", "success")
    return redirect(url_for("organizer_dashboard"))


@app.get("/organizer/events/<int:event_id>")
@login_required
def manage_taikai(event_id):
    event = require_taikai_review_access(event_id)
    event = get_db().execute(
        "SELECT * FROM Taikai WHERE id = ?",
        (event_id,),
    ).fetchone()
    is_owner = event["organizer_id"] == session["user_id"] or current_user_is_admin()
    entries = get_db().execute(
        """
        SELECT entries.id, entries.entry_category, entries.status, entries.applied_at,
               entries.motivation, users.name AS user_name, teams.name AS team_name
        FROM entries
        LEFT JOIN users ON users.id = entries.user_id
        LEFT JOIN teams ON teams.id = entries.team_id
        WHERE entries.taikai_id = ?
        ORDER BY entries.applied_at, entries.id
        """,
        (event_id,),
    ).fetchall() if is_owner else []
    prizes = get_db().execute(
        """
        SELECT id, title, prize_type, amount, reward_detail, winner_count
        FROM hackathon_prizes
        WHERE taikai_id = ?
        ORDER BY display_order, id
        """,
        (event_id,),
    ).fetchall()
    submissions = get_db().execute(
        """
        SELECT submissions.id, submissions.entry_id, submissions.product_title,
               submissions.summary, submissions.repo_url, submissions.demo_url,
               submissions.slide_url, submissions.video_url,
               COALESCE(teams.name, users.name, '参加者') AS entrant_name
        FROM submissions
        JOIN entries ON entries.id = submissions.entry_id
        LEFT JOIN teams ON teams.id = entries.team_id
        LEFT JOIN users ON users.id = entries.user_id
        WHERE submissions.taikai_id = ?
        ORDER BY submissions.submitted_at, submissions.id
        """,
        (event_id,),
    ).fetchall()
    winners = get_db().execute(
        """
        SELECT prize_winners.prize_id, prize_winners.submission_id,
               hackathon_prizes.title AS prize_title,
               submissions.product_title, prize_winners.comment
        FROM prize_winners
        JOIN hackathon_prizes ON hackathon_prizes.id = prize_winners.prize_id
        JOIN submissions ON submissions.id = prize_winners.submission_id
        WHERE submissions.taikai_id = ?
        ORDER BY prize_winners.awarded_at, prize_winners.id
        """,
        (event_id,),
    ).fetchall()
    award_form = AwardForm()
    award_form.prize_id.choices = [(0, "賞を選択")] + [
        (prize["id"], prize["title"]) for prize in prizes
    ]
    award_form.submission_id.choices = [(0, "作品を選択")] + [
        (
            submission["id"],
            f"{submission['product_title']}（{submission['entrant_name']}）",
        )
        for submission in submissions
    ]
    judges = []
    if is_owner:
        judges = get_db().execute(
            """
            SELECT users.id, users.name, users.email
            FROM taikai_judges
            JOIN users ON users.id = taikai_judges.user_id
            WHERE taikai_judges.taikai_id = ?
            ORDER BY users.name
            """,
            (event_id,),
        ).fetchall()
    return render_template(
        "organizer_manage.html",
        event=event,
        entries=entries,
        prizes=prizes,
        submissions=submissions,
        winners=winners,
        status_form=EntryStatusForm(),
        prize_form=PrizeForm(),
        award_form=award_form,
        action_form=ActionForm(),
        judge_form=JudgeForm(),
        judges=judges,
        is_owner=is_owner,
        delete_form=ConfirmDeleteForm(),
    )


@app.post("/organizer/events/<int:event_id>/entries/<int:entry_id>/status")
@login_required
def update_entry_status(event_id, entry_id):
    require_taikai_owner(event_id)
    form = EntryStatusForm()
    if not form.validate_on_submit():
        flash("受付状況を選択してください。", "danger")
        return redirect(url_for("manage_taikai", event_id=event_id))
    cursor = get_db().execute(
        """
        UPDATE entries SET status = ?
        WHERE id = ? AND taikai_id = ?
        """,
        (form.status.data, entry_id, event_id),
    )
    if cursor.rowcount == 0:
        abort(404)
    get_db().commit()
    flash("エントリー状況を更新しました。", "success")
    return redirect(url_for("manage_taikai", event_id=event_id))


@app.post("/organizer/events/<int:event_id>/prizes")
@login_required
def create_prize(event_id):
    require_taikai_owner(event_id)
    form = PrizeForm()
    if not form.validate_on_submit():
        flash("賞の入力内容を確認してください。", "danger")
        return redirect(url_for("manage_taikai", event_id=event_id))
    get_db().execute(
        """
        INSERT INTO hackathon_prizes
            (taikai_id, title, prize_type, amount, reward_detail, winner_count)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            event_id,
            form.title.data.strip(),
            form.prize_type.data,
            form.amount.data or 0,
            form.reward_detail.data.strip() or None if form.reward_detail.data else None,
            form.winner_count.data,
        ),
    )
    get_db().commit()
    flash("賞を追加しました。", "success")
    return redirect(url_for("manage_taikai", event_id=event_id))


@app.route(
    "/organizer/events/<int:event_id>/prizes/<int:prize_id>/edit",
    methods=["GET", "POST"],
)
@login_required
def edit_prize(event_id, prize_id):
    require_taikai_owner(event_id)
    prize = get_db().execute(
        "SELECT * FROM hackathon_prizes WHERE id = ? AND taikai_id = ?",
        (prize_id, event_id),
    ).fetchone()
    if prize is None:
        abort(404)
    form = PrizeForm()
    if request.method == "GET":
        form = PrizeForm(
            data={
                "title": prize["title"],
                "prize_type": prize["prize_type"],
                "amount": prize["amount"],
                "reward_detail": prize["reward_detail"] or "",
                "winner_count": prize["winner_count"],
            }
        )
    elif form.validate_on_submit():
        current_winners = get_db().execute(
            "SELECT COUNT(*) FROM prize_winners WHERE prize_id = ?",
            (prize_id,),
        ).fetchone()[0]
        if form.winner_count.data < current_winners:
            flash("受賞済みの件数より少ない受賞枠には変更できません。", "warning")
        else:
            get_db().execute(
                """
                UPDATE hackathon_prizes
                SET title = ?, prize_type = ?, amount = ?, reward_detail = ?,
                    winner_count = ?
                WHERE id = ? AND taikai_id = ?
                """,
                (
                    form.title.data.strip(),
                    form.prize_type.data,
                    form.amount.data or 0,
                    form.reward_detail.data.strip() or None
                    if form.reward_detail.data
                    else None,
                    form.winner_count.data,
                    prize_id,
                    event_id,
                ),
            )
            get_db().commit()
            flash("賞の内容を更新しました。", "success")
            return redirect(url_for("manage_taikai", event_id=event_id))
    return render_template(
        "prize_form.html",
        form=form,
        page_title="賞を編集",
        event_id=event_id,
    )


@app.post("/organizer/events/<int:event_id>/prizes/<int:prize_id>/delete")
@login_required
def delete_prize(event_id, prize_id):
    require_taikai_owner(event_id)
    form = ActionForm()
    if not form.validate_on_submit():
        flash("賞を削除できませんでした。", "danger")
        return redirect(url_for("manage_taikai", event_id=event_id))
    cursor = get_db().execute(
        "DELETE FROM hackathon_prizes WHERE id = ? AND taikai_id = ?",
        (prize_id, event_id),
    )
    if cursor.rowcount == 0:
        abort(404)
    get_db().commit()
    flash("賞を削除しました。", "success")
    return redirect(url_for("manage_taikai", event_id=event_id))


@app.post("/organizer/events/<int:event_id>/judges")
@login_required
def add_taikai_judge(event_id):
    require_taikai_owner(event_id)
    form = JudgeForm()
    if not form.validate_on_submit():
        flash("審査員のメールアドレスを確認してください。", "danger")
        return redirect(url_for("manage_taikai", event_id=event_id))
    judge = get_db().execute(
        """
        SELECT id, totp_enabled, role
        FROM users WHERE lower(email) = ?
        """,
        (form.email.data.strip().lower(),),
    ).fetchone()
    if judge is None:
        flash("登録済みのユーザーが見つかりません。", "warning")
        return redirect(url_for("manage_taikai", event_id=event_id))
    if not judge["totp_enabled"]:
        flash("審査員は先にログインし、2段階認証を設定する必要があります。", "warning")
        return redirect(url_for("manage_taikai", event_id=event_id))
    if judge["role"] == "admin":
        flash("管理者はすでにすべての大会を審査できます。", "info")
        return redirect(url_for("manage_taikai", event_id=event_id))
    get_db().execute(
        """
        INSERT OR IGNORE INTO taikai_judges (taikai_id, user_id, assigned_by)
        VALUES (?, ?, ?)
        """,
        (event_id, judge["id"], session["user_id"]),
    )
    get_db().commit()
    flash("この大会の審査員に追加しました。", "success")
    return redirect(url_for("manage_taikai", event_id=event_id))


@app.post("/organizer/events/<int:event_id>/judges/<int:user_id>/remove")
@login_required
def remove_taikai_judge(event_id, user_id):
    require_taikai_owner(event_id)
    form = ActionForm()
    if not form.validate_on_submit():
        flash("審査員を削除できませんでした。", "danger")
        return redirect(url_for("manage_taikai", event_id=event_id))
    cursor = get_db().execute(
        "DELETE FROM taikai_judges WHERE taikai_id = ? AND user_id = ?",
        (event_id, user_id),
    )
    if cursor.rowcount == 0:
        abort(404)
    get_db().commit()
    flash("大会の審査員から削除しました。", "success")
    return redirect(url_for("manage_taikai", event_id=event_id))


@app.route("/entries/<int:entry_id>/submission", methods=["GET", "POST"])
@login_required
def submit_work(entry_id):
    entry = get_db().execute(
        """
        SELECT entries.id, entries.taikai_id, entries.user_id, entries.team_id,
               entries.status, Taikai.title AS event_title,
               Taikai.submission_deadline, Taikai.is_published
        FROM entries
        JOIN Taikai ON Taikai.id = entries.taikai_id
        WHERE entries.id = ?
        """,
        (entry_id,),
    ).fetchone()
    if entry is None:
        abort(404)
    if not entry["is_published"]:
        abort(404)
    if entry["status"] != "approved":
        abort(403)

    owns_entry = entry["user_id"] == session["user_id"]
    if entry["team_id"] is not None:
        owns_entry = bool(
            get_db().execute(
                """
                SELECT 1 FROM team_members
                WHERE team_id = ? AND user_id = ? AND status = 'joined'
                """,
                (entry["team_id"], session["user_id"]),
            ).fetchone()
        )
    if not owns_entry:
        abort(403)

    deadline_passed = bool(
        entry["submission_deadline"]
        and datetime.now() > datetime.fromisoformat(entry["submission_deadline"])
    )
    if request.method == "POST" and deadline_passed:
        abort(403, description="成果物の提出締切を過ぎています。")

    existing = get_db().execute(
        "SELECT * FROM submissions WHERE entry_id = ?",
        (entry_id,),
    ).fetchone()
    if request.method == "GET":
        form = SubmissionForm(
            data={
                "product_title": existing["product_title"] if existing else "",
                "summary": existing["summary"] if existing else "",
                "repo_url": existing["repo_url"] if existing else "",
                "demo_url": existing["demo_url"] if existing else "",
                "slide_url": existing["slide_url"] if existing else "",
                "video_url": existing["video_url"] if existing else "",
                "publish_publicly": bool(existing and existing["is_public"]),
            }
        )
    else:
        form = SubmissionForm()
        if form.validate_on_submit():
            values = (
                form.product_title.data.strip(),
                form.summary.data.strip(),
                form.repo_url.data.strip() or None if form.repo_url.data else None,
                form.demo_url.data.strip() or None if form.demo_url.data else None,
                form.slide_url.data.strip() or None if form.slide_url.data else None,
                form.video_url.data.strip() or None if form.video_url.data else None,
                int(form.publish_publicly.data),
            )
            if existing:
                get_db().execute(
                    """
                    UPDATE submissions
                    SET product_title = ?, summary = ?, repo_url = ?, demo_url = ?,
                        slide_url = ?, video_url = ?, is_public = ?,
                        submitted_at = CURRENT_TIMESTAMP
                    WHERE entry_id = ?
                    """,
                    (*values, entry_id),
                )
                flash("提出内容と公開設定を更新しました。", "success")
            else:
                get_db().execute(
                    """
                    INSERT INTO submissions
                        (taikai_id, entry_id, product_title, summary, repo_url,
                         demo_url, slide_url, video_url, is_public)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (entry["taikai_id"], entry_id, *values),
                )
                flash(
                    "成果物を提出し、継続開発作品一覧に公開しました。"
                    if form.publish_publicly.data
                    else "成果物を提出しました。公開設定は提出画面から変更できます。",
                    "success",
                )
            get_db().commit()
            return redirect(
                url_for(
                    "hackathon_detail",
                    event_type="internal",
                    event_id=entry["taikai_id"],
                )
            )
        flash("入力内容を確認してください。", "danger")

    return render_template(
        "submission_form.html",
        form=form,
        event_title=entry["event_title"],
        entry_id=entry_id,
        submission_closed=deadline_passed,
        submission_exists=existing is not None,
        publication_form=SubmissionPublicationForm(
            data={
                "publish_publicly": bool(existing and existing["is_public"]),
            }
        ),
    )


@app.post("/entries/<int:entry_id>/publication")
@login_required
def update_submission_publication(entry_id):
    entry = get_db().execute(
        """
        SELECT entries.id, entries.user_id, entries.team_id, entries.status,
               Taikai.is_published
        FROM entries
        JOIN Taikai ON Taikai.id = entries.taikai_id
        WHERE entries.id = ?
        """,
        (entry_id,),
    ).fetchone()
    if entry is None or not entry["is_published"]:
        abort(404)
    if entry["status"] != "approved":
        abort(403)

    owns_entry = entry["user_id"] == session["user_id"]
    if entry["team_id"] is not None:
        owns_entry = bool(
            get_db().execute(
                """
                SELECT 1 FROM team_members
                WHERE team_id = ? AND user_id = ? AND status = 'joined'
                """,
                (entry["team_id"], session["user_id"]),
            ).fetchone()
        )
    if not owns_entry:
        abort(403)
    if get_db().execute(
        "SELECT 1 FROM submissions WHERE entry_id = ?",
        (entry_id,),
    ).fetchone() is None:
        abort(404)

    form = SubmissionPublicationForm()
    if not form.validate_on_submit():
        flash("公開設定を確認してください。", "danger")
        return redirect(url_for("submit_work", entry_id=entry_id))

    get_db().execute(
        "UPDATE submissions SET is_public = ? WHERE entry_id = ?",
        (int(form.publish_publicly.data), entry_id),
    )
    get_db().commit()
    flash(
        "作品を継続開発作品一覧に公開しました。"
        if form.publish_publicly.data
        else "作品を継続開発作品一覧から非公開にしました。",
        "success",
    )
    return redirect(url_for("submit_work", entry_id=entry_id))


@app.post("/organizer/events/<int:event_id>/awards")
@login_required
def create_award(event_id):
    require_taikai_review_access(event_id)
    form = AwardForm()
    prizes = get_db().execute(
        "SELECT id, title FROM hackathon_prizes WHERE taikai_id = ?",
        (event_id,),
    ).fetchall()
    submissions = get_db().execute(
        """
        SELECT id, product_title FROM submissions
        WHERE taikai_id = ?
        """,
        (event_id,),
    ).fetchall()
    form.prize_id.choices = [(0, "賞を選択")] + [
        (prize["id"], prize["title"]) for prize in prizes
    ]
    form.submission_id.choices = [(0, "作品を選択")] + [
        (submission["id"], submission["product_title"])
        for submission in submissions
    ]
    if not form.validate_on_submit():
        flash("賞と作品を選択してください。", "danger")
        return redirect(url_for("manage_taikai", event_id=event_id))

    prize = get_db().execute(
        """
        SELECT id, winner_count FROM hackathon_prizes
        WHERE id = ? AND taikai_id = ?
        """,
        (form.prize_id.data, event_id),
    ).fetchone()
    submission = get_db().execute(
        "SELECT id FROM submissions WHERE id = ? AND taikai_id = ?",
        (form.submission_id.data, event_id),
    ).fetchone()
    if prize is None or submission is None:
        abort(400)
    existing_award = get_db().execute(
        "SELECT 1 FROM prize_winners WHERE prize_id = ? AND submission_id = ?",
        (prize["id"], submission["id"]),
    ).fetchone()
    winner_count = get_db().execute(
        "SELECT COUNT(*) FROM prize_winners WHERE prize_id = ?",
        (prize["id"],),
    ).fetchone()[0]
    if existing_award:
        flash("この作品はすでにこの賞を受賞しています。", "warning")
        return redirect(url_for("manage_taikai", event_id=event_id))
    if winner_count >= prize["winner_count"]:
        flash("この賞の受賞枠はすべて登録済みです。", "warning")
        return redirect(url_for("manage_taikai", event_id=event_id))

    get_db().execute(
        """
        INSERT INTO prize_winners (prize_id, submission_id, comment)
        VALUES (?, ?, ?)
        """,
        (
            prize["id"],
            submission["id"],
            form.comment.data.strip() or None if form.comment.data else None,
        ),
    )
    get_db().commit()
    flash("受賞結果を登録しました。大会詳細に公開されます。", "success")
    return redirect(url_for("manage_taikai", event_id=event_id))


@app.post("/organizer/events/<int:event_id>/awards/<int:prize_id>/<int:submission_id>/delete")
@login_required
def delete_award(event_id, prize_id, submission_id):
    require_taikai_review_access(event_id)
    form = ActionForm()
    if not form.validate_on_submit():
        flash("受賞結果を削除できませんでした。", "danger")
        return redirect(url_for("manage_taikai", event_id=event_id))
    cursor = get_db().execute(
        """
        DELETE FROM prize_winners
        WHERE prize_id = ? AND submission_id = ?
          AND prize_id IN (SELECT id FROM hackathon_prizes WHERE taikai_id = ?)
          AND submission_id IN (SELECT id FROM submissions WHERE taikai_id = ?)
        """,
        (prize_id, submission_id, event_id, event_id),
    )
    if cursor.rowcount == 0:
        abort(404)
    get_db().commit()
    flash("受賞結果を削除しました。", "success")
    return redirect(url_for("manage_taikai", event_id=event_id))


@app.post("/hackathons/<int:event_id>/entries")
@login_required
def create_entry(event_id):
    event = get_db().execute(
        "SELECT id, is_published FROM Taikai WHERE id = ?",
        (event_id,),
    ).fetchone()
    if event is None:
        abort(404)
    if not event["is_published"]:
        abort(404)

    user_id = session["user_id"]
    teams = get_db().execute(
        """
        SELECT teams.id, teams.name
        FROM teams
        JOIN team_members ON team_members.team_id = teams.id
        WHERE teams.taikai_id = ?
          AND team_members.user_id = ? AND team_members.status = 'joined'
        ORDER BY teams.name
        """,
        (event_id, user_id),
    ).fetchall()
    form = EntryForm()
    form.team_id.choices = [(0, "チームを選択")] + [
        (team["id"], team["name"]) for team in teams
    ]

    if not form.validate_on_submit():
        flash("入力内容を確認してください。", "danger")
        return redirect(url_for("hackathon_detail", event_type="internal", event_id=event_id))

    entry_category = form.entry_category.data
    team_id = form.team_id.data if entry_category == "team" else None
    if entry_category == "team" and not team_id:
        flash("チームエントリーには所属チームを選択してください。", "danger")
        return redirect(url_for("hackathon_detail", event_type="internal", event_id=event_id))

    if entry_category == "team":
        duplicate = get_db().execute(
            """
            SELECT 1 FROM entries
            WHERE taikai_id = ? AND team_id = ? AND status <> 'canceled'
            LIMIT 1
            """,
            (event_id, team_id),
        ).fetchone()
        entry_user_id = None
    else:
        duplicate = get_db().execute(
            """
            SELECT 1 FROM entries
            WHERE taikai_id = ? AND user_id = ? AND entry_category = 'individual'
              AND status <> 'canceled'
            LIMIT 1
            """,
            (event_id, user_id),
        ).fetchone()
        entry_user_id = user_id
        team_id = None

    if duplicate:
        flash("この大会にはすでにエントリー済みです。", "warning")
        return redirect(url_for("hackathon_detail", event_type="internal", event_id=event_id))

    get_db().execute(
        """
        INSERT INTO entries (taikai_id, entry_category, user_id, team_id, motivation)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            event_id,
            entry_category,
            entry_user_id,
            team_id,
            (form.motivation.data or "").strip() or None,
        ),
    )
    get_db().commit()
    flash("エントリーを受け付けました。", "success")
    return redirect(url_for("hackathon_detail", event_type="internal", event_id=event_id))


@app.route("/register", methods=["GET", "POST"])
def register():
    form = RegistrationForm()
    if form.validate_on_submit():
        secret = pyotp.random_base32()
        try:
            get_db().execute(
                """
                INSERT INTO users
                    (name, email, password_hash, bio, skills, github_url,
                     portfolio_url, role, totp_secret, totp_enabled)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'participant', ?, 0)
                """,
                (
                    form.name.data.strip(),
                    form.email.data.strip().lower(),
                    generate_password_hash(form.password.data),
                    form.bio.data.strip() or None if form.bio.data else None,
                    form.skills.data.strip() or None if form.skills.data else None,
                    form.github_url.data.strip() or None if form.github_url.data else None,
                    form.portfolio_url.data.strip() or None
                    if form.portfolio_url.data
                    else None,
                    secret,
                )
            )
            user_id = get_db().execute(
                "SELECT id FROM users WHERE email = ?",
                (form.email.data.strip().lower(),),
            ).fetchone()["id"]
            get_db().commit()
        except sqlite3.IntegrityError:
            get_db().rollback()
            form.email.errors.append("このメールアドレスはすでに登録されています。")
        else:
            session.clear()
            session["totp_setup_user_id"] = user_id
            flash("アカウントを登録しました。続けて2段階認証を設定してください。", "success")
            return redirect(url_for("totp_setup"))

    return render_template("register.html", form=form)


@app.route("/two-factor/setup", methods=["GET", "POST"])
def totp_setup():
    user_id = session.get("totp_setup_user_id")
    if not user_id:
        return redirect(url_for("login"))
    user = get_db().execute(
        "SELECT id, email, totp_secret, totp_enabled FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        session.clear()
        abort(404)
    if user["totp_enabled"]:
        session.clear()
        flash("2段階認証はすでに設定されています。ログインしてください。", "info")
        return redirect(url_for("login"))

    form = VerificationForm()
    if form.validate_on_submit():
        attempt_key = f"totp:{user_id}:{request.remote_addr}"
        if not _auth_attempt_allowed(attempt_key):
            flash("認証試行回数が上限に達しました。しばらく待ってから再試行してください。", "danger")
        elif not verify_two_factor_code(user["id"], user["totp_secret"], form.code.data):
            _record_auth_attempt(attempt_key)
            flash("認証コードが正しくありません。認証アプリの時刻を確認してください。", "danger")
        else:
            _clear_auth_attempt(attempt_key)
            get_db().execute(
                "UPDATE users SET totp_enabled = 1 WHERE id = ?",
                (user["id"],),
            )
            get_db().commit()
            recovery_codes = issue_recovery_codes(user["id"])
            complete_login(user["id"])
            flash("2段階認証を有効にしました。", "success")
            return render_template(
                "recovery_codes.html",
                recovery_codes=recovery_codes,
                first_setup=True,
            )

    totp_uri = pyotp.TOTP(user["totp_secret"]).provisioning_uri(
        name=user["email"],
        issuer_name="Hackathon Platform",
    )
    return render_template(
        "totp_setup.html",
        form=form,
        secret=user["totp_secret"],
        totp_uri=totp_uri,
    )


@app.route("/login/two-factor", methods=["GET", "POST"])
def login_two_factor():
    user_id = session.get("pending_2fa_user_id")
    if not user_id:
        return redirect(url_for("login"))
    user = get_db().execute(
        "SELECT id, totp_secret, totp_enabled FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        session.clear()
        abort(404)
    if not user["totp_enabled"] or not user["totp_secret"]:
        session.clear()
        session["totp_setup_user_id"] = user_id
        return redirect(url_for("totp_setup"))

    form = VerificationForm()
    if form.validate_on_submit():
        attempt_key = f"totp:{user_id}:{request.remote_addr}"
        if not _auth_attempt_allowed(attempt_key):
            flash("認証試行回数が上限に達しました。しばらく待ってから再試行してください。", "danger")
        elif verify_two_factor_code(user["id"], user["totp_secret"], form.code.data):
            _clear_auth_attempt(attempt_key)
            complete_login(user["id"])
            flash("ログインしました。", "success")
            return redirect(url_for("index"))
        else:
            _record_auth_attempt(attempt_key)
            flash("認証コードまたは未使用のリカバリーコードが違います。", "danger")
    return render_template("two_factor_login.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id") and session.get("auth_version") == AUTH_VERSION:
        return redirect(url_for("index"))
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        attempt_key = f"login:{email}:{request.remote_addr}"
        if not _auth_attempt_allowed(attempt_key):
            flash("ログイン試行回数が上限に達しました。しばらく待ってから再試行してください。", "danger")
            return render_template("login.html", form=form)
        user = get_db().execute(
            """
            SELECT id, password_hash, totp_secret, totp_enabled
            FROM users WHERE email = ?
            """,
            (email,),
        ).fetchone()

        if user and check_password_hash(user["password_hash"], form.password.data):
            _clear_auth_attempt(attempt_key)
            session.clear()
            if not user["totp_secret"]:
                secret = pyotp.random_base32()
                get_db().execute(
                    "UPDATE users SET totp_secret = ?, totp_enabled = 0 WHERE id = ?",
                    (secret, user["id"]),
                )
                get_db().commit()
            if user["totp_enabled"]:
                session["pending_2fa_user_id"] = user["id"]
                return redirect(url_for("login_two_factor"))
            session["totp_setup_user_id"] = user["id"]
            return redirect(url_for("totp_setup"))

        _record_auth_attempt(attempt_key)
        flash("メールアドレスまたはパスワードが違います。", "danger")

    return render_template("login.html", form=form)


@app.route("/account/profile", methods=["GET", "POST"])
@login_required
def edit_profile():
    user = get_db().execute(
        """
        SELECT email, name, bio, skills, github_url, portfolio_url
        FROM users WHERE id = ?
        """,
        (session["user_id"],),
    ).fetchone()
    if user is None:
        session.clear()
        return redirect(url_for("login"))
    form = ProfileForm()
    if request.method == "GET":
        form = ProfileForm(
            data={
                "name": user["name"],
                "bio": user["bio"] or "",
                "skills": user["skills"] or "",
                "github_url": user["github_url"] or "",
                "portfolio_url": user["portfolio_url"] or "",
            }
        )
    elif form.validate_on_submit():
        get_db().execute(
            """
            UPDATE users
            SET name = ?, bio = ?, skills = ?, github_url = ?, portfolio_url = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                form.name.data.strip(),
                form.bio.data.strip() or None if form.bio.data else None,
                form.skills.data.strip() or None if form.skills.data else None,
                form.github_url.data.strip() or None if form.github_url.data else None,
                form.portfolio_url.data.strip() or None
                if form.portfolio_url.data
                else None,
                session["user_id"],
            ),
        )
        get_db().commit()
        flash("プロフィールを更新しました。", "success")
        return redirect(url_for("edit_profile"))
    return render_template("profile_form.html", form=form, email=user["email"])


@app.get("/members")
def member_directory():
    query = request.args.get("q", "").strip()[:100]
    search = f"%{query}%"
    members = get_db().execute(
        """
        SELECT id, name, bio, skills
        FROM users
        WHERE id != ?
          AND (name LIKE ? OR bio LIKE ? OR skills LIKE ?)
        ORDER BY updated_at DESC, name
        LIMIT 100
        """,
        (
            session.get("user_id", 0),
            search,
            search,
            search,
        ),
    ).fetchall()
    return render_template("members.html", members=members, query=query)


@app.get("/members/<int:member_id>")
def member_profile(member_id):
    member = get_db().execute(
        """
        SELECT id, name, bio, skills, github_url, portfolio_url
        FROM users
        WHERE id = ?
        """,
        (member_id,),
    ).fetchone()
    if member is None:
        abort(404)
    return render_template("member_profile.html", member=member)


@app.get("/account/security")
@login_required
def account_security():
    recovery_count = get_db().execute(
        """
        SELECT COUNT(*) FROM totp_recovery_codes
        WHERE user_id = ? AND used_at IS NULL
        """,
        (session["user_id"],),
    ).fetchone()[0]
    return render_template(
        "account_security.html",
        recovery_count=recovery_count,
        reset_form=TOTPResetForm(),
        verification_form=VerificationForm(),
    )


@app.post("/account/security/totp/reset")
@login_required
def reset_totp():
    form = TOTPResetForm()
    user = get_db().execute(
        "SELECT password_hash FROM users WHERE id = ?",
        (session["user_id"],),
    ).fetchone()
    if user is None:
        session.clear()
        return redirect(url_for("login"))
    if not form.validate_on_submit() or not check_password_hash(
        user["password_hash"],
        form.password.data or "",
    ):
        flash("パスワードが正しくありません。認証アプリは変更されていません。", "danger")
        return redirect(url_for("account_security"))
    get_db().execute(
        """
        UPDATE users
        SET totp_secret = ?, totp_enabled = 0, totp_last_counter = NULL
        WHERE id = ?
        """,
        (pyotp.random_base32(), session["user_id"]),
    )
    get_db().execute(
        "DELETE FROM totp_recovery_codes WHERE user_id = ?",
        (session["user_id"],),
    )
    get_db().commit()
    user_id = session["user_id"]
    session.clear()
    session["totp_setup_user_id"] = user_id
    flash("新しい認証アプリを設定してください。", "info")
    return redirect(url_for("totp_setup"))


@app.post("/account/security/recovery-codes/regenerate")
@login_required
def regenerate_recovery_codes():
    form = VerificationForm()
    user = get_db().execute(
        "SELECT totp_secret FROM users WHERE id = ?",
        (session["user_id"],),
    ).fetchone()
    if (
        not form.validate_on_submit()
        or user is None
        or not verify_two_factor_code(session["user_id"], user["totp_secret"], form.code.data)
    ):
        flash("認証コードが正しくありません。リカバリーコードは変更されていません。", "danger")
        return redirect(url_for("account_security"))
    recovery_codes = issue_recovery_codes(session["user_id"])
    return render_template(
        "recovery_codes.html",
        recovery_codes=recovery_codes,
        first_setup=False,
    )


@app.post("/logout")
@login_required
def logout():
    form = ActionForm()
    if not form.validate_on_submit():
        abort(400)
    session.clear()
    flash("ログアウトしました。", "success")
    return redirect(url_for("index"))


@app.before_request
def ensure_database():
    initialize_database()
    if session.get("user_id") and session.get("auth_version") != AUTH_VERSION:
        session.clear()


@app.cli.command("seed")
def seed_database():
    initialize_database()
    with app.open_resource("database/seed.sql") as seed_file:
        get_db().executescript(seed_file.read().decode("utf-8"))
    print("Sample hackathons were added.")


from baton_integration import register_baton

register_baton(app, get_db)

@app.get("/users/<int:user_id>")
def user_profile(user_id):
    user = get_db().execute(
        "SELECT id, name, bio, skills, github_url, portfolio_url FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        abort(404)

    # 主催している大会(公開中のみ)
    events = get_db().execute(
        """
        SELECT id, title, hizuke, event_format FROM Taikai
        WHERE organizer_id = ? AND is_published = 1
        ORDER BY hizuke
        """,
        (user_id,),
    ).fetchall()

    # メンバーを募集中のチーム(非公開の大会のチームは出さない)
    teams = get_db().execute(
        """
        SELECT teams.id, teams.name, teams.recruiting_role, team_members.role,
               COALESCE(Taikai.title, Taikaikizon.title) AS event_title
        FROM teams
        JOIN team_members ON team_members.team_id = teams.id
        LEFT JOIN Taikai ON Taikai.id = teams.taikai_id
        LEFT JOIN Taikaikizon ON Taikaikizon.id = teams.taikaikizon_id
        WHERE team_members.user_id = ? AND team_members.status = 'joined'
          AND teams.is_recruiting = 1
          AND (teams.taikai_id IS NULL OR Taikai.is_published = 1)
        ORDER BY teams.name
        """,
        (user_id,),
    ).fetchall()

    return render_template("user_profile.html", user=user, events=events, teams=teams)


@app.route("/hackathons/new", methods=["GET", "POST"])
@login_required
def hackathon_new():
    csrf_form = ActionForm()
    if request.method == "GET":
        return render_template("hackathon_new.html", form={}, errors=[], csrf_form=csrf_form)

    # 入力を受け取る(項目名は一覧の event と同じ)
    form = {
        "title": request.form.get("title", "").strip(),
        "gaiyou": request.form.get("gaiyou", "").strip(),
        "hizuke": request.form.get("hizuke", ""),
        "zikann": request.form.get("zikann", ""),
        "demoday": request.form.get("demoday", ""),
        "event_format": request.form.get("event_format", ""),
        "theme": request.form.get("theme", "").strip(),
        "technologies": request.form.get("technologies", "").strip(),
        "syou": request.form.get("syou", "").strip(),
    }

    # 入力チェック
    errors = []
    if not csrf_form.validate_on_submit():
        errors.append("送信に失敗しました。もう一度お試しください。")
    if not form["title"]:
        errors.append("大会名を入力してください。")
    if not form["gaiyou"]:
        errors.append("概要を入力してください。")
    if not form["hizuke"]:
        errors.append("開始日を入力してください。")
    if form["event_format"] not in ["online", "offline", "hybrid"]:
        errors.append("開催形式を選んでください。")
    if form["demoday"] and form["hizuke"] and form["demoday"] < form["hizuke"]:
        errors.append("発表日は開始日以降にしてください。")

    if errors:
        return render_template("hackathon_new.html", form=form, errors=errors, csrf_form=csrf_form)

    # 主催大会(Taikai)として保存。公開状態にするので、すぐ一覧に出る
    get_db().execute(
        """
        INSERT INTO Taikai
            (organizer_id, title, hizuke, zikann, demoday, is_published,
             event_format, theme, technologies, has_prize,
             syou, taikai_ruuru, gaiyou)
        VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, '', ?)
        """,
        (
            session["user_id"],
            form["title"],
            form["hizuke"],
            form["zikann"],
            form["demoday"],
            form["event_format"],
            form["theme"] or None,
            form["technologies"] or None,
            int(bool(form["syou"])),  # 賞の内容があれば「賞・特典あり」
            form["syou"],
            form["gaiyou"],
        ),
    )
    get_db().commit()

    flash("大会を募集しました。ルールなどは主催者ページから追加できます。", "success")
    return redirect(url_for("index", type="internal"))


if __name__ == "__main__":
    app.run()