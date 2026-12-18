"""初回起動時に入れるサンプルデータ(架空のハッカソンチーム)"""
from extensions import db
from models import AgendaItem, Duty, Item, Member, Project, now_ms
from services.team import DUTY_DEFS

MIN = 60 * 1000

MEMBERS = [
    (
        "tora",
        "とら",
        "#f7e463",
        "リーダー・発表",
        "全体の進行、発表スライド、提出物",
        "発表スライドの骨組みを完成させる",
        "ok",
    ),
    (
        "sato",
        "さとう",
        "#4fc1c6",
        "バックエンド",
        "Flask API、DB、デプロイ",
        "投稿APIを本番サーバーで動かす",
        "ok",
    ),
    (
        "mina",
        "みな",
        "#ff9a7a",
        "フロント・地図",
        "Leaflet、画面のHTML/CSS/JS",
        "地図に全投稿のピンを出す",
        "help",
    ),
    (
        "ken",
        "けん",
        "#9aa8ff",
        "認証・インフラ",
        "ログイン、APIキー管理、Git運用",
        "ログイン機能を仮で動かす",
        "worry",
    ),
]

DUTIES = {
    "facil": "tora",
    "note": "sato",
    "time": "ken",
    "present": "tora",
    "demo": "mina",
    "submit": None,
}


def seed_if_empty():
    if db.session.get(Project, 1):
        return
    seed()


def seed():
    current_time = now_ms()
    db.session.add(
        Project(
            id=1,
            name="写真スポット共有アプリ / 学内ハッカソン",
            deadline=current_time + 19 * 3600 * 1000 + 22 * MIN,
        )
    )

    for sort_order, (member_id, name, color, role, scope, goal, state) in enumerate(
        MEMBERS
    ):
        db.session.add(
            Member(
                id=member_id,
                name=name,
                color=color,
                role=role,
                scope=scope,
                goal=goal,
                state=state,
                sort=sort_order,
            )
        )

    for key, *_ in DUTY_DEFS:
        db.session.add(Duty(key=key, member_id=DUTIES.get(key)))

    agenda_items = [
        ("各自の進捗共有", 5),
        ("画像保存の方式を決める", 10),
        ("デモの流れと担当", 5),
    ]
    for sort_order, (title, minutes) in enumerate(agenda_items):
        db.session.add(
            AgendaItem(title=title, minutes=minutes, sort=sort_order)
        )

    rows = [
        {
            "k": "meet",
            "tx": "キックオフ:作るもの・役割分担",
            "sum": "決定 3件 / TODO 4件",
            "ts": current_time - 310 * MIN,
        },
        {
            "k": "decide",
            "tx": "バックエンドはFlask、フロントは素のJavaScript",
            "why": "全員Pythonは授業で触っている。Reactは覚える時間がない",
            "alt": "React + FastAPI",
            "ts": current_time - 305 * MIN,
        },
        {
            "k": "decide",
            "tx": "地図はLeafletを使う",
            "why": "無料でAPIキーがいらない",
            "alt": "Google Maps(課金設定が必要)",
            "ts": current_time - 303 * MIN,
        },
        {
            "k": "todo",
            "tx": "投稿APIとDB設計",
            "who": "sato",
            "ok": True,
            "ts": current_time - 300 * MIN,
        },
        {
            "k": "todo",
            "tx": "地図画面にピンを表示",
            "who": "mina",
            "ts": current_time - 299 * MIN,
        },
        {
            "k": "todo",
            "tx": "発表スライドの骨組み",
            "who": "tora",
            "ts": current_time - 298 * MIN,
        },
        {
            "k": "todo",
            "tx": "ログイン機能",
            "who": "ken",
            "ts": current_time - 297 * MIN,
        },
        {
            "k": "decide",
            "tx": "画像はまずサーバーのローカルに保存",
            "why": "クラウドの設定に時間を取られたくない。デモはローカルで足りる",
            "alt": "Firebase Storage",
            "ts": current_time - 200 * MIN,
        },
        {
            "k": "block",
            "tx": "フロントからPOSTするとCORSエラーになる",
            "who": "sato",
            "open": False,
            "sol": (
                "flask-corsを入れて CORS(app) を追加。"
                "開発中だけ全オリジン許可にした"
            ),
            "helper": "sato",
            "ts": current_time - 180 * MIN,
        },
        {
            "k": "tip",
            "tx": "Flaskを再起動しても変更が反映されない",
            "sol": "flask run --debug で起動すると保存のたびに自動リロードされる",
            "who": "tora",
            "ts": current_time - 160 * MIN,
        },
        {
            "k": "hand",
            "who": "sato",
            "to": "ken",
            "done": "投稿API(POST /posts)とpostsテーブルを作成",
            "wip": "画像アップロードはローカル保存まで",
            "stuck": "CORSエラーで1時間溶けた。flask-corsを入れて解決",
            "next": "フロントから投稿APIを呼ぶ部分",
            "br": "feature/post-api",
            "ts": current_time - 120 * MIN,
        },
        {
            "k": "block",
            "tx": "git pullしたらコンフリクトでapp.pyが壊れた",
            "who": "ken",
            "open": False,
            "sol": (
                "VS Codeのマージエディタで両方の変更を残した。"
                "今後はapp.pyをルートごとにファイル分割する"
            ),
            "helper": "sato",
            "ts": current_time - 100 * MIN,
        },
        {"k": "todo", "tx": "デモ動画を撮る", "ts": current_time - 60 * MIN},
        {"k": "todo", "tx": "READMEに起動手順を書く", "ts": current_time - 50 * MIN},
        {
            "k": "block",
            "tx": "Leafletのピンが2つ目以降表示されない",
            "who": "mina",
            "ts": current_time - 42 * MIN,
        },
        {"k": "todo", "tx": "本番サーバーにデプロイ", "ts": current_time - 30 * MIN},
        {
            "k": "hand",
            "who": "mina",
            "to": "",
            "done": "地図の表示とクリックで座標を取る処理",
            "wip": "複数ピンの表示(ブロッカー参照)",
            "stuck": "マーカーをループで追加するとき同じ変数を上書きしている気がする",
            "next": "ピンをクリックしたら写真を表示",
            "br": "feature/map",
            "ts": current_time - 15 * MIN,
        },
        {
            "k": "block",
            "tx": "本番用のAPIキーを誰が持っているか分からない",
            "who": "ken",
            "ts": current_time - 8 * MIN,
        },
    ]
    for row in rows:
        item = Item.from_payload(row)
        if item.kind == "block" and not item.is_open:
            item.sol_at = item.ts + 8 * MIN
        db.session.add(item)

    db.session.commit()


def reset():
    db.drop_all()
    db.create_all()
    seed()
