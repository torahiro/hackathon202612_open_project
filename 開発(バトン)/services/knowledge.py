"""ハマりどころ辞書と、詰まった内容に対する技術・手法のヒント"""
from .similarity import find_similar, similarity

# キーワード → 使えそうな技術・ツール
# 自分たちのチームでよく使う技術に合わせて、自由に足したり書き換えたりしてOK
KNOWLEDGE_BASE = [
    {"kw": ["cors", "オリジン", "access-control"], "tech": [
        ("flask-cors", "pip install flask-cors で入れて CORS(app)。本番は許可するオリジンを絞る"),
        ("同じオリジンで配信", "フロントのHTMLもFlaskのstaticから配信すればCORS自体が起きない"),
        ("開発サーバーのプロキシ", "Viteなどを使うなら proxy 設定でAPIを同じオリジンに見せる")]},
    {"kw": ["leaflet", "ピン", "マーカー", "地図", "marker"], "tech": [
        ("L.layerGroup / featureGroup", "マーカーをグループに追加してまとめて地図に載せる。消すのも clearLayers() で一発"),
        ("ループの変数スコープ", "for文で var を使うと同じ変数を上書きする。let/const か forEach に変える"),
        ("fitBounds", "featureGroup.getBounds() で全ピンが入るように表示範囲を合わせる"),
        ("invalidateSize", "タブ切り替え後に地図が崩れるなら map.invalidateSize() を呼ぶ")]},
    {"kw": ["apiキー", "キー", "環境変数", "secret", "トークン", "token", "パスワード", ".env"], "tech": [
        (".env + python-dotenv", "キーは.envに書き、os.getenvで読む。.envは.gitignoreに入れる"),
        ("デプロイ先の環境変数", "Render・Railwayなどの管理画面でキーを登録する"),
        ("共有ルールを決める", "誰がどのキーを持つかをバトンの決定事項に残す。チャットに直接貼らない")]},
    {"kw": ["デプロイ", "本番", "公開", "サーバー", "render", "heroku", "railway"], "tech": [
        ("Render / Railway", "GitHub連携でFlaskをそのまま公開できる。無料枠ではスリープに注意"),
        ("gunicorn", "本番は flask run ではなく gunicorn app:app で起動する"),
        ("永続ディスク・外部DB", "無料のサーバーは再起動でファイルやSQLiteが消えることがある。外部DBやストレージを使う")]},
    {"kw": ["db", "データベース", "sql", "sqlite", "テーブル", "マイグレーション", "消える"], "tech": [
        ("Flask-SQLAlchemy", "SQLを手書きせずPythonのクラスでテーブルを扱う"),
        ("Flask-Migrate", "テーブル定義の変更を履歴で管理し、メンバー間でそろえる"),
        ("DB Browser for SQLite", "中身をGUIで確認して、保存されているかをまず確かめる")]},
    {"kw": ["ログイン", "認証", "auth", "セッション", "oauth", "google認証"], "tech": [
        ("Flask-Login", "ログイン状態の管理をライブラリに任せる"),
        ("Firebase Authentication", "Googleログインなどを短時間で導入できる"),
        ("デモはダミーユーザー", "時間がなければ固定ユーザーでログイン済みにしてデモを優先する")]},
    {"kw": ["画像", "アップロード", "ファイル", "写真", "upload"], "tech": [
        ("secure_filename", "werkzeugの関数でファイル名を安全にしてから保存"),
        ("Pillow", "保存前にリサイズして容量と表示速度を改善"),
        ("Cloudinary / Firebase Storage", "画像をクラウドに置けばサーバーの容量や消失を気にしなくてよい")]},
    {"kw": ["git", "コンフリクト", "conflict", "マージ", "merge", "ブランチ", "pull", "push"], "tech": [
        ("VS Codeのマージエディタ", "両方の変更を見比べながらコンフリクトを解消できる"),
        ("小さくこまめにPR", "大きなファイルを同時に触らないよう、ファイル分割と担当分けをする"),
        ("git stash", "作業中の変更を一時退避してからpullする")]},
    {"kw": ["遅い", "重い", "パフォーマンス", "タイムアウト", "固まる"], "tech": [
        ("DevToolsのNetwork / Performance", "どのリクエストや処理が時間を食っているかを測る"),
        ("ページング・件数制限", "一度に全件取らず、表示する分だけ取る"),
        ("キャッシュ", "同じデータを何度も取らないように保持する")]},
    {"kw": ["fetch", "非同期", "promise", "await", "json", "api", "400", "404", "500"], "tech": [
        ("DevToolsのNetworkタブ", "送ったリクエストと返ってきたステータス・本文を確認する"),
        ("async/await", "thenの連鎖をやめて順番を読みやすくする"),
        ("Flaskのログ", "サーバー側のターミナルにエラーが出ていないか見る")]},
    {"kw": ["表示されない", "undefined", "null", "動かない", "真っ白", "エラー", "error"], "tech": [
        ("DevToolsのConsole", "赤いエラーの1行目と行番号をまず確認する"),
        ("console.log / print", "値がどこまで想定どおりかを途中で出力して絞り込む")]},
    {"kw": ["スマホ", "レスポンシブ", "css", "レイアウト", "崩れる"], "tech": [
        ("DevToolsのデバイスモード", "スマホ幅で表示を確認しながら直す"),
        ("flexbox / grid", "位置合わせはfloatではなくflexかgridで"),
        ("viewportのmetaタグ", "スマホで小さく表示されるなら入っているか確認")]},
    {"kw": ["import", "modulenotfound", "pip", "インストール", "バージョン", "環境構築", "venv"], "tech": [
        ("venv", "プロジェクトごとに仮想環境を作り、環境の違いをなくす"),
        ("requirements.txt", "pip freeze > requirements.txt で全員同じライブラリをそろえる"),
        ("READMEに起動手順", "環境構築の手順を引き継ぎのためにREADMEへ残す")]},
    {"kw": ["間に合わない", "時間", "スコープ", "終わらない", "締切"], "tech": [
        ("MoSCoW分析", "Must / Should / Could / Won't に分けて、Mustだけをまず完成させる"),
        ("モックデータでデモ", "動かない部分は固定データで見せ、発表で「今後の実装」と説明する")]},
]

METHODS = [
    "エラー文をそのまま検索", "最小再現コードを作る", "ラバーダック(声に出して説明)",
    "コメントアウトで二分探索", "公式ドキュメント・GitHub Issueを見る", "15分詰まったら相談",
]


def build_dict(items):
    """記録から辞書のエントリを作る。解決したブロッカー・手入力・引き継ぎのハマりどころ"""
    entries = []
    for item in items:
        if item.kind == "block" and not item.is_open and item.sol:
            entries.append(
                {
                    "id": item.id,
                    "p": item.text,
                    "s": item.sol,
                    "who": item.who,
                    "ts": item.sol_at or item.ts,
                    "src": "ブロッカー",
                }
            )
        elif item.kind == "tip":
            entries.append(
                {
                    "id": item.id,
                    "p": item.text,
                    "s": item.sol,
                    "who": item.who,
                    "ts": item.ts,
                    "src": "手入力",
                }
            )
        elif item.kind == "hand" and item.stuck:
            solution = "(引き継ぎに記載)" if "解決" in item.stuck else ""
            entries.append(
                {
                    "id": item.id,
                    "p": item.stuck,
                    "s": solution,
                    "who": item.who,
                    "ts": item.ts,
                    "src": "引き継ぎ",
                }
            )
    entries.sort(key=lambda entry: entry["ts"], reverse=True)
    return entries


def search_dict(entries, query):
    normalized_query = (query or "").strip()
    if not normalized_query:
        return entries
    query_lower = normalized_query.lower()
    scored = []
    for entry in entries:
        searchable_text = entry["p"] + " " + entry["s"]
        score = (
            9
            if query_lower in searchable_text.lower()
            else similarity(normalized_query, searchable_text)
        )
        if score >= 0.25:
            scored.append((score, entry))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [entry for _, entry in scored]


def tech_hints(text, limit=5):
    normalized_text = str(text or "").lower()
    hits = []
    for entry in KNOWLEDGE_BASE:
        match_count = sum(
            1 for keyword in entry["kw"] if keyword in normalized_text
        )
        if match_count:
            hits.append((match_count, entry))
    hits.sort(key=lambda x: x[0], reverse=True)
    technologies = [
        technology
        for _, entry in hits[:2]
        for technology in entry["tech"]
    ]
    return [
        {"tech": name, "how": description}
        for name, description in technologies[:limit]
    ]


def hints_for(blocker, entries):
    return {
        "similar": find_similar(blocker.text, entries, skip_id=blocker.id),
        "tech": tech_hints(blocker.text),
        "methods": METHODS,
    }
