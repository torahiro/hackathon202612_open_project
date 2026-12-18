import ipaddress
import os
import socket
import sqlite3
import urllib.error
import json
import urllib.request
from datetime import datetime
from functools import wraps
from urllib.parse import urlparse

from flask import (Flask, g, render_template, request, redirect, url_for,
                   session, flash, abort)
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__, instance_relative_config=True)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

# データベースは instance/ フォルダに置く(Flaskの標準的な置き場所)
os.makedirs(app.instance_path, exist_ok=True)
DB_PATH = os.path.join(app.instance_path, "revive.db")

# 以前の場所(app.pyと同じフォルダ)にDBがあれば instance/ へ移動する
OLD_DB_PATH = os.path.join(BASE_DIR, "revive.db")
if os.path.exists(OLD_DB_PATH) and not os.path.exists(DB_PATH):
    os.replace(OLD_DB_PATH, DB_PATH)

# バトン(チーム開発の打ち合わせ・引き継ぎアプリ)との連携
# バトンは5000番、Reviveは5001番で同時に起動する
BATON_URL = os.environ.get("BATON_URL", "http://127.0.0.1:5000").rstrip("/")
REVIVE_PORT = int(os.environ.get("REVIVE_PORT", "5001"))
# リプの種類 → バトンに送るときの記録の種類
TO_BATON_KIND = {"improve": "todo", "usecase": "todo", "bug": "block"}

# アプリの状態(放置を見える化する)
STATUSES = {
    "active":  "開発継続中",
    "public":  "公開・運用中",
    "paused":  "止まっている",
    "handoff": "引き継ぎ募集",
}
# リプ(フィードバック)の種類
REPLY_KINDS = {
    "good":     "いいね",
    "improve":  "改善案",
    "bug":      "バグ報告",
    "question": "質問",
    "usecase":  "新たな使い道の提案",
}
REVIVE_GOAL = 5  # 「使いたい」がこの数を超えたら再開を後押し
# デプロイ先
PLATFORMS = ["PythonAnywhere", "Render", "Vercel", "Netlify", "GitHub Pages",
             "Streamlit Cloud", "Firebase", "Heroku", "その他"]


# ---------- DB ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        bio TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS apps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        summary TEXT NOT NULL,
        description TEXT DEFAULT '',
        hackathon TEXT DEFAULT '',
        tech TEXT DEFAULT '',
        demo_url TEXT DEFAULT '',
        repo_url TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS replies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        app_id INTEGER NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        body TEXT NOT NULL,
        resolved INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS likes (
        app_id INTEGER NOT NULL REFERENCES apps(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        PRIMARY KEY (app_id, user_id)
    );
    """)
    # 既存DBにデプロイ用の列を追加(v2)
    cols = {r[1] for r in db.execute("PRAGMA table_info(apps)")}
    for name, ddl in [("platform", "TEXT DEFAULT ''"),
                      ("is_live", "INTEGER"),          # 1=稼働中 0=停止 NULL=未確認
                      ("checked_at", "TEXT DEFAULT ''"),
                      ("baton_url", "TEXT DEFAULT ''")]:      # チームのバトンのURL
        if name not in cols:
            db.execute(f"ALTER TABLE apps ADD COLUMN {name} {ddl}")
    # リプをバトンに送ったかどうか
    if "sent_to_baton" not in {r[1] for r in db.execute("PRAGMA table_info(replies)")}:
        db.execute("ALTER TABLE replies ADD COLUMN sent_to_baton INTEGER NOT NULL DEFAULT 0")
    db.commit()
    db.close()


# ---------- デプロイURLの生存確認 ----------
def is_public_url(url):
    """http(s)で、社内・ローカル宛てでないURLだけ許可"""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        for info in socket.getaddrinfo(p.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
    except (socket.gaierror, ValueError):
        return False
    return True


def check_live(url):
    """URLにアクセスして動いているか確認。1=稼働中 / 0=停止"""
    if not url or not is_public_url(url):
        return 0
    req = urllib.request.Request(url, headers={"User-Agent": "Revive-LiveCheck/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=6) as res:
            return 1 if res.status < 400 else 0
    except urllib.error.HTTPError as e:
        # 405などはサーバー自体は動いている
        return 1 if e.code in (401, 403, 405) else 0
    except Exception:
        return 0


def update_live(app_id, url):
    db = get_db()
    db.execute("UPDATE apps SET is_live=?, checked_at=? WHERE id=?",
               (check_live(url), now(), app_id))
    db.commit()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ---------- 認証 ----------
def current_user():
    uid = session.get("user_id")
    if uid is None:
        return None
    return get_db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not current_user():
            flash("ログインしてください")
            return redirect(url_for("login", next=request.script_root + request.path))
        return f(*a, **kw)
    return wrapper


@app.context_processor
def inject():
    return dict(me=current_user(), STATUSES=STATUSES,
                REPLY_KINDS=REPLY_KINDS, REVIVE_GOAL=REVIVE_GOAL,
                PLATFORMS=PLATFORMS, TO_BATON_KIND=TO_BATON_KIND,
                linked_to_baton=linked_to_baton)


def linked_to_baton(a):
    """このアプリが、連携先として設定したバトンとつながっているか"""
    return bool(a["baton_url"]) and a["baton_url"].startswith(BATON_URL)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["username"].strip()
        pw = request.form["password"]
        if not name or len(pw) < 4:
            flash("ユーザー名とパスワード(4文字以上)を入力してください")
        else:
            try:
                db = get_db()
                cur = db.execute(
                    "INSERT INTO users(username,password_hash,created_at) VALUES(?,?,?)",
                    (name, generate_password_hash(pw), now()))
                db.commit()
                session["user_id"] = cur.lastrowid
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                flash("そのユーザー名は使われています")
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = get_db().execute("SELECT * FROM users WHERE username=?",
                             (request.form["username"].strip(),)).fetchone()
        if u and check_password_hash(u["password_hash"], request.form["password"]):
            session["user_id"] = u["id"]
            nxt = request.args.get("next", "")
            safe = nxt.startswith("/") and not nxt.startswith("//")
            return redirect(nxt if safe else url_for("index"))
        flash("ユーザー名かパスワードが違います")
    return render_template("auth.html", mode="login")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ---------- タイムライン ----------
APP_LIST_SQL = """
SELECT a.*, u.username,
  (SELECT COUNT(*) FROM likes l WHERE l.app_id=a.id) AS like_count,
  (SELECT COUNT(*) FROM replies r WHERE r.app_id=a.id) AS reply_count,
  (SELECT COUNT(*) FROM likes l WHERE l.app_id=a.id AND l.user_id=?) AS liked
FROM apps a JOIN users u ON u.id=a.user_id
"""


@app.route("/")
def index():
    sort = request.args.get("sort", "new")
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    me = current_user()

    where, params = [], [me["id"] if me else -1]
    if q:
        where.append("(a.title LIKE ? OR a.summary LIKE ? OR a.tech LIKE ? OR a.hackathon LIKE ?)")
        params += [f"%{q}%"] * 4
    if status in STATUSES:
        where.append("a.status=?")
        params.append(status)
    if sort == "deployed":  # デプロイ済み(公開URLあり)だけ
        where.append("a.demo_url != ''")
    sql = APP_LIST_SQL + (" WHERE " + " AND ".join(where) if where else "")
    order = {
        "new": "a.created_at DESC",
        "popular": "like_count DESC, a.created_at DESC",
        # 需要はあるのに止まっている=復活させたいアプリ
        "revive": "(a.status IN ('paused','handoff')) DESC, like_count DESC",
        "deployed": "a.is_live DESC, like_count DESC",
    }.get(sort, "a.created_at DESC")
    apps = get_db().execute(sql + " ORDER BY " + order, params).fetchall()
    return render_template("index.html", apps=apps, sort=sort, q=q, status=status)


# ---------- 投稿 ----------
def form_values():
    f = request.form
    v = {k: f.get(k, "").strip() for k in
         ["title", "summary", "description", "hackathon", "tech",
          "demo_url", "repo_url", "status", "platform", "baton_url"]}
    if v["platform"] not in PLATFORMS:
        v["platform"] = ""
    return v


def validate_urls(v):
    if not v["demo_url"]:
        return "公開URLは必須です。デプロイしたアプリのURLを入力してください"
    for key, label in [("demo_url", "公開URL"), ("repo_url", "リポジトリURL"),
                       ("baton_url", "バトンのURL")]:
        if v[key] and not v[key].startswith(("http://", "https://")):
            return f"{label}は http:// か https:// で始めてください"
    return None


@app.route("/apps/new", methods=["GET", "POST"])
@login_required
def new_app():
    if request.method == "POST":
        v = form_values()
        err = None if v["title"] and v["summary"] else "アプリ名・ひとこと紹介・公開URLは必須です"
        err = err or validate_urls(v)
        if err:
            flash(err)
            return render_template("edit.html", v=v, app_id=None)
        if v["status"] not in STATUSES:
            v["status"] = "active"
        db = get_db()
        cur = db.execute("""INSERT INTO apps(user_id,title,summary,description,hackathon,
            tech,demo_url,repo_url,status,platform,baton_url,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (current_user()["id"], v["title"], v["summary"], v["description"],
             v["hackathon"], v["tech"], v["demo_url"], v["repo_url"], v["status"],
             v["platform"], v["baton_url"], now(), now()))
        db.commit()
        if v["demo_url"]:
            update_live(cur.lastrowid, v["demo_url"])
            if not get_db().execute("SELECT is_live FROM apps WHERE id=?", (cur.lastrowid,)).fetchone()[0]:
                flash("投稿しました。ただし公開URLにアクセスできませんでした。URLやデプロイ状態を確認してください")
        return redirect(url_for("detail", app_id=cur.lastrowid))
    # バトンの「Reviveに投稿」から来たときは、チームの情報を入力済みにする
    v = {k: request.args.get(k, "").strip() for k in
         ["title", "summary", "description", "hackathon", "tech",
          "demo_url", "repo_url", "baton_url"]}
    v["status"] = "active"
    if v["baton_url"]:
        flash("バトンからチームの情報を読み込みました。内容を確認して投稿してください")
    return render_template("edit.html", v=v, app_id=None)


def own_app_or_403(app_id):
    a = get_db().execute("SELECT * FROM apps WHERE id=?", (app_id,)).fetchone()
    if not a:
        abort(404)
    if a["user_id"] != current_user()["id"]:
        abort(403)
    return a


@app.route("/apps/<int:app_id>/edit", methods=["GET", "POST"])
@login_required
def edit_app(app_id):
    a = own_app_or_403(app_id)
    if request.method == "POST":
        v = form_values()
        err = validate_urls(v)
        if err:
            flash(err)
            return render_template("edit.html", v=v, app_id=app_id)
        if v["status"] not in STATUSES:
            v["status"] = a["status"]
        db = get_db()
        db.execute("""UPDATE apps SET title=?,summary=?,description=?,hackathon=?,tech=?,
            demo_url=?,repo_url=?,status=?,platform=?,baton_url=?,updated_at=? WHERE id=?""",
            (v["title"] or a["title"], v["summary"] or a["summary"], v["description"],
             v["hackathon"], v["tech"], v["demo_url"], v["repo_url"], v["status"],
             v["platform"], v["baton_url"], now(), app_id))
        db.commit()
        if v["demo_url"] != a["demo_url"]:
            update_live(app_id, v["demo_url"])
        return redirect(url_for("detail", app_id=app_id))
    return render_template("edit.html", v=dict(a), app_id=app_id)


@app.route("/apps/<int:app_id>/delete", methods=["POST"])
@login_required
def delete_app(app_id):
    own_app_or_403(app_id)
    db = get_db()
    db.execute("DELETE FROM apps WHERE id=?", (app_id,))
    db.commit()
    flash("削除しました")
    return redirect(url_for("index"))


@app.route("/apps/<int:app_id>/check", methods=["POST"])
@login_required
def check_app(app_id):
    """「今動いてる?」を誰でも再確認できる(放置の見える化)"""
    a = get_db().execute("SELECT * FROM apps WHERE id=?", (app_id,)).fetchone()
    if not a:
        abort(404)
    if a["demo_url"]:
        update_live(app_id, a["demo_url"])
    return redirect(url_for("detail", app_id=app_id))


# ---------- 詳細・リプ・いいね ----------
@app.route("/apps/<int:app_id>")
def detail(app_id):
    me = current_user()
    db = get_db()
    a = db.execute(APP_LIST_SQL + " WHERE a.id=?",
                   (me["id"] if me else -1, app_id)).fetchone()
    if not a:
        abort(404)
    kind = request.args.get("kind", "")
    rsql = """SELECT r.*, u.username FROM replies r JOIN users u ON u.id=r.user_id
              WHERE r.app_id=?"""
    rparams = [app_id]
    if kind in REPLY_KINDS:
        rsql += " AND r.kind=?"
        rparams.append(kind)
    replies = db.execute(rsql + " ORDER BY r.created_at DESC", rparams).fetchall()
    counts = {k: 0 for k in REPLY_KINDS}
    for row in db.execute("SELECT kind, COUNT(*) c FROM replies WHERE app_id=? GROUP BY kind", (app_id,)):
        counts[row["kind"]] = row["c"]
    likers = db.execute("""SELECT u.username FROM likes l JOIN users u ON u.id=l.user_id
                           WHERE l.app_id=? ORDER BY l.created_at DESC LIMIT 20""", (app_id,)).fetchall()
    return render_template("detail.html", a=a, replies=replies, counts=counts,
                           likers=likers, kind=kind)


@app.route("/apps/<int:app_id>/reply", methods=["POST"])
@login_required
def reply(app_id):
    kind = request.form.get("kind", "good")
    body = request.form.get("body", "").strip()
    if kind not in REPLY_KINDS or not body:
        flash("種類と内容を入力してください")
    else:
        db = get_db()
        db.execute("INSERT INTO replies(app_id,user_id,kind,body,created_at) VALUES(?,?,?,?,?)",
                   (app_id, current_user()["id"], kind, body[:1000], now()))
        db.commit()
    return redirect(url_for("detail", app_id=app_id) + "#replies")


@app.route("/replies/<int:reply_id>/resolve", methods=["POST"])
@login_required
def resolve_reply(reply_id):
    db = get_db()
    r = db.execute("SELECT r.*, a.user_id owner FROM replies r JOIN apps a ON a.id=r.app_id WHERE r.id=?",
                   (reply_id,)).fetchone()
    if not r:
        abort(404)
    if r["owner"] != current_user()["id"]:
        abort(403)
    db.execute("UPDATE replies SET resolved=1-resolved WHERE id=?", (reply_id,))
    db.commit()
    return redirect(url_for("detail", app_id=r["app_id"]) + "#replies")


@app.route("/replies/<int:reply_id>/to-baton", methods=["POST"])
@login_required
def reply_to_baton(reply_id):
    """改善案・バグ報告などのリプを、チームのバトンにTODO/ブロッカーとして送る"""
    db = get_db()
    r = db.execute("""SELECT r.*, a.user_id owner, a.title, a.baton_url
                      FROM replies r JOIN apps a ON a.id=r.app_id WHERE r.id=?""",
                   (reply_id,)).fetchone()
    if not r:
        abort(404)
    if r["owner"] != current_user()["id"]:
        abort(403)
    back = redirect(url_for("detail", app_id=r["app_id"]) + "#replies")
    if r["kind"] not in TO_BATON_KIND or not linked_to_baton(r):
        flash("このリプはバトンに送れません")
        return back
    if r["sent_to_baton"]:
        flash("このリプはすでにバトンに送っています")
        return back

    payload = {"k": TO_BATON_KIND[r["kind"]],
               "tx": f"[Revive] {REPLY_KINDS[r['kind']]}: {r['body']}"[:500]}
    # 送り先は設定で決めたBATON_URLだけ(投稿者が入力したURLには送らない)
    req = urllib.request.Request(
        BATON_URL + "/api/items", data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=6):
            pass
    except Exception:
        flash("バトンに送れませんでした。バトンが起動しているか確認してください")
        return back
    db.execute("UPDATE replies SET sent_to_baton=1 WHERE id=?", (reply_id,))
    db.commit()
    label = "ブロッカー" if payload["k"] == "block" else "TODO"
    flash(f"バトンの{label}に追加しました")
    return back


@app.route("/apps/<int:app_id>/like", methods=["POST"])
@login_required
def like(app_id):
    db = get_db()
    uid = current_user()["id"]
    if db.execute("SELECT 1 FROM likes WHERE app_id=? AND user_id=?", (app_id, uid)).fetchone():
        db.execute("DELETE FROM likes WHERE app_id=? AND user_id=?", (app_id, uid))
    else:
        db.execute("INSERT INTO likes(app_id,user_id,created_at) VALUES(?,?,?)", (app_id, uid, now()))
    db.commit()
    back = request.referrer or url_for("detail", app_id=app_id)
    return redirect(back)


# ---------- ユーザーページ ----------
@app.route("/users/<username>")
def user_page(username):
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if not u:
        abort(404)
    me = current_user()
    apps = db.execute(APP_LIST_SQL + " WHERE a.user_id=? ORDER BY a.created_at DESC",
                      (me["id"] if me else -1, u["id"])).fetchall()
    liked = db.execute(APP_LIST_SQL + """ JOIN likes lk ON lk.app_id=a.id AND lk.user_id=?
                       ORDER BY lk.created_at DESC""",
                       (me["id"] if me else -1, u["id"])).fetchall()
    return render_template("user.html", u=u, apps=apps, liked=liked)


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=REVIVE_PORT)
