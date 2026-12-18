"""データベースのテーブル定義

時刻はすべてミリ秒のUNIX時間(int)で持つ。JavaScriptの Date.now() と同じ単位。
"""
import hashlib
import json
import time

from extensions import db

# 記録の種類
KINDS = {
    "decide": "決定事項",
    "todo": "TODO",
    "block": "ブロッカー",
    "hand": "引き継ぎ",
    "meet": "ミーティング",
    "tip": "辞書",
}


def now_ms():
    return int(time.time() * 1000)


class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer, unique=True)
    name = db.Column(db.String(200), nullable=False)
    deadline = db.Column(db.BigInteger, nullable=False)
    meet_start = db.Column(db.BigInteger)  # ミーティング中なら開始時刻

    def to_dict(self):
        return {
            "name": self.name,
            "deadline": self.deadline,
            "meetStart": self.meet_start,
        }


class Member(db.Model):
    id = db.Column(db.String(32), primary_key=True)
    workspace_id = db.Column(db.Integer)
    name = db.Column(db.String(50), nullable=False)
    color = db.Column(db.String(16), default="#c9d0ee")
    role = db.Column(db.String(100), default="")
    scope = db.Column(db.String(200), default="")
    goal = db.Column(db.String(200), default="")
    state = db.Column(db.String(10), default="ok")  # ok / worry / help
    sort = db.Column(db.Integer, default=0)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "role": self.role or "",
            "scope": self.scope or "",
            "goal": self.goal or "",
            "state": self.state or "ok",
        }


class Duty(db.Model):
    """当日の係(進行役・発表者など)"""

    key = db.Column(db.String(20), primary_key=True)
    workspace_id = db.Column(db.Integer)
    member_id = db.Column(db.String(32), db.ForeignKey("member.id"))


class AgendaItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer)
    title = db.Column(db.String(200), nullable=False)
    minutes = db.Column(db.Integer, default=5)
    status = db.Column(db.String(10), default="todo")  # todo / done
    sort = db.Column(db.Integer, default=0)

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "minutes": self.minutes,
            "status": self.status,
        }


class MeetingNote(db.Model):
    """ミーティング中の下書き。終了時に Item へ移す"""

    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer)
    kind = db.Column(db.String(10), nullable=False)
    text = db.Column(db.String(500), nullable=False)
    who = db.Column(db.String(32), default="")
    why = db.Column(db.String(500), default="")
    alt = db.Column(db.String(500), default="")
    ts = db.Column(db.BigInteger, default=now_ms)

    def to_dict(self):
        return {
            "id": self.id,
            "k": self.kind,
            "tx": self.text,
            "who": self.who or "",
            "why": self.why or "",
            "alt": self.alt or "",
            "ts": self.ts,
        }


class Item(db.Model):
    """タイムラインに並ぶすべての記録(決定・TODO・ブロッカー・引き継ぎ・ミーティング・辞書)"""

    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer)
    kind = db.Column(db.String(10), nullable=False, index=True)
    text = db.Column(db.String(500), default="")
    who = db.Column(db.String(32), default="")
    to = db.Column(db.String(32), default="")
    ts = db.Column(db.BigInteger, default=now_ms, index=True)
    # TODO
    ok = db.Column(db.Boolean, default=False)
    # 決定事項
    why = db.Column(db.String(500), default="")
    alt = db.Column(db.String(500), default="")
    # ブロッカー・辞書
    is_open = db.Column(db.Boolean, default=False)
    sol = db.Column(db.String(1000), default="")
    sol_at = db.Column(db.BigInteger)
    helper = db.Column(db.String(32), default="")
    ai_json = db.Column(db.Text, default="")
    # 引き継ぎ
    done = db.Column(db.String(1000), default="")
    wip = db.Column(db.String(1000), default="")
    stuck = db.Column(db.String(1000), default="")
    next_step = db.Column(db.String(1000), default="")
    branch = db.Column(db.String(200), default="")
    # ミーティング
    summary = db.Column(db.String(200), default="")

    # 画面(JavaScript)側のキー名とカラム名の対応
    FIELD_MAP = {
        "tx": "text",
        "who": "who",
        "to": "to",
        "ok": "ok",
        "why": "why",
        "alt": "alt",
        "open": "is_open",
        "sol": "sol",
        "helper": "helper",
        "done": "done",
        "wip": "wip",
        "stuck": "stuck",
        "next": "next_step",
        "br": "branch",
        "sum": "summary",
    }

    @classmethod
    def from_payload(cls, data):
        item = cls(kind=data["k"])
        for key, column in cls.FIELD_MAP.items():
            if key in data and data[key] is not None:
                value = data[key]
                if isinstance(value, str):
                    value = value.strip()
                setattr(item, column, value)
        if "ts" in data:
            item.ts = int(data["ts"])
        if item.kind == "block" and "open" not in data:
            item.is_open = True
        return item

    @property
    def ai(self):
        try:
            return json.loads(self.ai_json) if self.ai_json else None
        except ValueError:
            return None

    def to_dict(self):
        data = {"id": self.id, "k": self.kind, "ts": self.ts}
        for key, column in self.FIELD_MAP.items():
            data[key] = getattr(self, column)
        data["solAt"] = self.sol_at
        data["ai"] = self.ai
        return data


HEALTH_CONDITIONS = {
    "good": "元気",
    "normal": "ふつう",
    "tired": "疲れ気味",
}

HEALTH_MOODS = {
    "good": "落ち着いている",
    "normal": "ふつう",
    "low": "気分が落ち込み気味",
}

HEALTH_REMINDERS = {
    "break": "チームのみんなで休憩しましょう。",
    "water": "水分補給をしましょう。",
    "check_in": "無理のないペースか、体調を確認しましょう。",
}

ICEBREAKER_PROMPTS = (
    "ハッカソンで作ってみたいものを、ひとことで言うと？",
    "チーム開発で自分が挑戦してみたい役割は？",
    "作業中に「楽しい！」と感じるのはどんな瞬間？",
    "休憩中に食べたいもの、飲みたいものは？",
    "一晩で新しいスキルを身につけられるなら、何を選ぶ？",
    "最近「これは便利！」と思った道具やアプリは？",
    "理想の作業BGMはどんな音楽？",
    "チームにひとつルールを追加するなら？",
    "完成した作品を、どんな人に使ってほしい？",
    "開発中に行き詰まったとき、気分転換に何をする？",
    "チームで作業するとき、自分が大切にしたいことは？",
    "今回のハッカソンで新しく試してみたいことは？",
)

QUIZ_QUESTIONS = (
    {
        "id": "git-commit",
        "question": "Gitで「commit」をすると、何が記録されますか？",
        "choices": (
            "変更内容のスナップショット",
            "インターネット接続の設定",
            "パソコンの電源状態",
            "Webサイトのアクセス数",
        ),
        "correct_index": 0,
        "explanation": "commitは、変更内容を履歴として記録する操作です。",
    },
    {
        "id": "html",
        "question": "HTMLの主な役割はどれですか？",
        "choices": (
            "通信を暗号化する",
            "Webページの構造を作る",
            "画像を撮影する",
            "データベースを自動で作る",
        ),
        "correct_index": 1,
        "explanation": "HTMLは見出しや文章など、ページの構造を表します。",
    },
    {
        "id": "css",
        "question": "CSSで主に設定するものはどれですか？",
        "choices": (
            "ユーザーのパスワード",
            "サーバーの電源",
            "見た目やレイアウト",
            "Gitの履歴",
        ),
        "correct_index": 2,
        "explanation": "CSSは色、文字、配置などWebページの見た目を整えます。",
    },
    {
        "id": "api",
        "question": "APIの説明として最も近いものはどれですか？",
        "choices": (
            "画面の色を決める画像形式",
            "キーボードの配列",
            "プログラムのバックアップ専用装置",
            "ソフトウェア同士が情報をやりとりする窓口",
        ),
        "correct_index": 3,
        "explanation": "APIを通じて、別のソフトウェアの機能やデータを利用できます。",
    },
    {
        "id": "json",
        "question": "JSONは主に何に使われますか？",
        "choices": (
            "動画を編集する方法",
            "データを保存・交換する形式",
            "画面を印刷する機械",
            "プログラムを高速化するCPU",
        ),
        "correct_index": 1,
        "explanation": "JSONは人にも機械にも読みやすいデータ交換形式です。",
    },
    {
        "id": "python-list",
        "question": "Pythonで複数の値を順番にまとめる基本的な型はどれですか？",
        "choices": (
            "bool",
            "None",
            "list",
            "break",
        ),
        "correct_index": 2,
        "explanation": "listは複数の値を順番に保持できます。",
    },
    {
        "id": "test",
        "question": "ソフトウェアのテストを行う主な理由はどれですか？",
        "choices": (
            "コードの文字色を変える",
            "インターネットを速くする",
            "ファイル名を自動で決める",
            "期待した動作をするか確かめる",
        ),
        "correct_index": 3,
        "explanation": "テストで、変更後も機能が意図どおり動くか確認できます。",
    },
    {
        "id": "https",
        "question": "HTTPSを使う主な目的はどれですか？",
        "choices": (
            "画像を小さくする",
            "Web通信を暗号化して保護する",
            "画面を大きく表示する",
            "キーボードを掃除する",
        ),
        "correct_index": 1,
        "explanation": "HTTPSは通信を暗号化し、盗み見や改ざんのリスクを下げます。",
    },
    {
        "id": "ux",
        "question": "使いやすいUIを考えるとき、特に大切なのはどれですか？",
        "choices": (
            "ボタンをできるだけ隠すこと",
            "利用者が次に何をすればよいか分かること",
            "説明をすべて専門用語にすること",
            "画面を毎回ランダムに変えること",
        ),
        "correct_index": 1,
        "explanation": "利用者が迷わず目的を達成できることが、使いやすさの基本です。",
    },
    {
        "id": "prototype",
        "question": "ハッカソンで早めにプロトタイプを作る利点はどれですか？",
        "choices": (
            "完成後の発表を必ず省略できる",
            "チーム内の相談が不要になる",
            "すべての不具合が自動で消える",
            "アイデアを早く試し、改善点を見つけられる",
        ),
        "correct_index": 3,
        "explanation": "早く形にすると、利用者の反応を見ながら方向を調整できます。",
    },
)

WEREWOLF_ROLES = {
    "werewolf": "人狼",
    "villager": "村人",
}


def daily_icebreaker(team_id, day):
    digest = hashlib.sha256(f"{team_id}:{day}".encode("utf-8")).digest()
    prompt_id = int.from_bytes(digest[:4], "big") % len(ICEBREAKER_PROMPTS)
    return prompt_id, ICEBREAKER_PROMPTS[prompt_id]


def daily_quiz(team_id, day):
    digest = hashlib.sha256(f"quiz:{team_id}:{day}".encode("utf-8")).digest()
    offset = int.from_bytes(digest[:4], "big") % len(QUIZ_QUESTIONS)
    return tuple(
        QUIZ_QUESTIONS[(offset + index) % len(QUIZ_QUESTIONS)]
        for index in range(5)
    )


class HealthCheckIn(db.Model):
    __tablename__ = "health_checkins"
    __table_args__ = (
        db.UniqueConstraint(
            "workspace_id",
            "user_id",
            "day",
            name="uq_health_checkin_workspace_user_day",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer, nullable=False, index=True)
    user_id = db.Column(db.Integer, nullable=False)
    member_id = db.Column(db.String(32), nullable=False)
    day = db.Column(db.String(10), nullable=False)
    condition = db.Column(db.String(20), nullable=False)
    mood = db.Column(db.String(20), nullable=False)
    sleep_hours = db.Column(db.Float, nullable=False)
    water_cups = db.Column(db.Integer, nullable=False)
    work_minutes = db.Column(db.Integer, nullable=False)
    break_minutes = db.Column(db.Integer, nullable=False)
    updated_at = db.Column(db.BigInteger, nullable=False, default=now_ms)


class HealthReminder(db.Model):
    __tablename__ = "health_reminders"

    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer, nullable=False, index=True)
    user_id = db.Column(db.Integer, nullable=False)
    member_id = db.Column(db.String(32), nullable=False)
    reminder_type = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.BigInteger, nullable=False, default=now_ms)


class IcebreakerAnswer(db.Model):
    __tablename__ = "icebreaker_answers"
    __table_args__ = (
        db.UniqueConstraint(
            "workspace_id",
            "user_id",
            "day",
            name="uq_icebreaker_answer_workspace_user_day",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer, nullable=False, index=True)
    user_id = db.Column(db.Integer, nullable=False)
    member_id = db.Column(db.String(32), nullable=False)
    day = db.Column(db.String(10), nullable=False)
    prompt_id = db.Column(db.Integer, nullable=False)
    response = db.Column(db.String(280), nullable=False)
    updated_at = db.Column(db.BigInteger, nullable=False, default=now_ms)


class QuizAnswer(db.Model):
    __tablename__ = "quiz_answers"
    __table_args__ = (
        db.UniqueConstraint(
            "workspace_id",
            "user_id",
            "day",
            "question_id",
            name="uq_quiz_answer_workspace_user_day_question",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer, nullable=False, index=True)
    user_id = db.Column(db.Integer, nullable=False)
    member_id = db.Column(db.String(32), nullable=False)
    day = db.Column(db.String(10), nullable=False)
    question_id = db.Column(db.String(50), nullable=False)
    choice_index = db.Column(db.Integer, nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False)
    updated_at = db.Column(db.BigInteger, nullable=False, default=now_ms)


class WerewolfGame(db.Model):
    __tablename__ = "werewolf_games"

    id = db.Column(db.Integer, primary_key=True)
    workspace_id = db.Column(db.Integer, nullable=False, index=True)
    created_by = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="lobby")
    winner = db.Column(db.String(20))
    created_at = db.Column(db.BigInteger, nullable=False, default=now_ms)


class WerewolfPlayer(db.Model):
    __tablename__ = "werewolf_players"
    __table_args__ = (
        db.UniqueConstraint("game_id", "user_id", name="uq_werewolf_game_user"),
    )

    id = db.Column(db.Integer, primary_key=True)
    game_id = db.Column(
        db.Integer,
        db.ForeignKey("werewolf_games.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    workspace_id = db.Column(db.Integer, nullable=False, index=True)
    user_id = db.Column(db.Integer, nullable=False)
    member_id = db.Column(db.String(32), nullable=False)
    role = db.Column(db.String(20))
    vote_user_id = db.Column(db.Integer)
