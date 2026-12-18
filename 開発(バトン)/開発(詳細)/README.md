# バトン

ハッカソンやチーム開発の「打ち合わせ」と「引き継ぎ」を支えるwebアプリです。
GitHubには残らない「なぜそう決めたか」「誰が困っているか」「次に誰が何をするか」を記録します。

## 起動方法

```bash
cd baton
python -m venv .venv
# Mac / Linux
source .venv/bin/activate
# Windows
.venv\Scripts\activate

pip install -r requirements.txt
python app.py
```

ブラウザで http://127.0.0.1:5000 を開きます。
初回起動時に `instance/baton.db`(SQLite)が作られ、サンプルデータが入ります。

## ハッカソンを探すとの統合

ハッカソンアプリを起動すると、ログイン済みのチームメンバーはチーム詳細ページの
「チーム開発ボードを開く」からバトンを利用できます。

```bash
cd "開発(プログラミング)/ハッカソンを探す"
pip install -r requirements.txt
python app.py
```

統合版では大会ごとのチームに専用ボードが作られます。記録やTODOはチーム間で分離され、
所属が承認されたメンバーだけがアクセスできます。ボードのリセットはチームリーダーのみ可能です。
データベースはハッカソンアプリの `instance/baton.db` に保存されます。

### 同じWi-Fiのメンバーにも開いてもらう

`.env.example` を `.env` にコピーして、次のように書き換えます。

```
BATON_HOST=0.0.0.0
BATON_DEBUG=0
```

`python app.py` で起動し、メンバーには `http://<起動したPCのIPアドレス>:5000` を開いてもらいます。
画面は8秒ごとに自動で同期されるので、ほかの人の記録もすぐ反映されます。

### 「Claudeにもっと聞く」を使う

`.env` に `ANTHROPIC_API_KEY=...` を書くと、ブロッカーのヒントにボタンが出ます。
キーがなければボタンは表示されず、ほかの機能はそのまま使えます。

## 機能

| タブ | できること |
| --- | --- |
| いまの状況 | 止まっていること・誰が何をしているか・決定事項・注意の通知を1画面で |
| 役割 | 担当範囲・今日のゴール・調子(順調/不安/助けて)、当日の係、仕事量のバランス |
| ミーティング | 議題ごとのタイマー、決定事項(理由・やめた案つき)/TODO/ブロッカーの記録 |
| 引き継ぎ | やったこと・途中・ハマったこと・次にやることのカード |
| ブロッカー・TODO | 過去の解決例・使えそうな技術・基本の手法のヒント、TODOボード |
| ハマりどころ辞書 | 解決方法がたまっていくチームのノウハウ集 |
| タイムライン | すべての記録を時系列で検索 |

## フォルダ構成

```
baton/
├── app.py              起動ファイル(create_app でアプリを組み立てる)
├── config.py           設定(.env で上書き)
├── extensions.py       SQLAlchemy の db
├── models.py           テーブル定義(Project, Member, Duty, AgendaItem, MeetingNote, Item)
├── seed.py             サンプルデータ
├── services/           画面やAPIから独立したロジック
│   ├── similarity.py   文章の似ている度合い(日本語は2文字ずつ比較)
│   ├── knowledge.py    ハマりどころ辞書と、技術・手法のヒント(KNOWLEDGE_BASE)
│   ├── team.py         係・仕事量・担当の推薦・注意の通知
│   └── ai.py           Claude API への問い合わせ
├── routes/             URLごとのAPI(Blueprint)
│   ├── pages.py        GET /
│   ├── api_state.py    GET /api/state, POST /api/reset
│   ├── api_items.py    記録の追加・更新、ブロッカーの解決
│   ├── api_team.py     役割・係
│   ├── api_meeting.py  アジェンダ・ミーティング中の記録・終了
│   └── api_hints.py    類似検索・辞書・ヒント・AI
├── templates/
│   ├── base.html
│   ├── index.html
│   └── partials/       タブごとのHTML(header, now, role, meet, hand, todo, dict, line)
├── static/
│   ├── css/            base.css(共通) / views.css(画面ごと)
│   └── js/
│       ├── main.js     タブ切り替え・カウントダウン・定期同期
│       ├── api.js      fetch のラッパー
│       ├── store.js    サーバーから受け取った状態
│       ├── utils.js    共通の小さな関数
│       └── views/      タブごとの処理(now, role, meet, hand, todo, dict, timeline …)
└── tests/test_api.py   python -m pytest で実行
```

## カスタマイズのヒント

- **技術の候補を増やす**:`services/knowledge.py` の `KNOWLEDGE_BASE` にキーワードと説明を足す
- **係を変える**:`services/team.py` の `DUTY_DEFS`
- **メンバーを変える**:`seed.py` の `MEMBERS` を書き換えて `instance/baton.db` を削除し、再起動
- **データを初期化する**:画面下の「サンプルデータに戻す」を2回押す。または `instance/baton.db` を削除

## API の一覧

| メソッド | URL | 内容 |
| --- | --- | --- |
| GET | /api/state | 画面全体の状態 |
| POST | /api/items | 記録を追加(k: decide / todo / block / hand / tip) |
| PATCH | /api/items/<id> | TODOの完了・担当の変更 |
| POST | /api/blockers/<id>/resolve | ブロッカーを解決(解決方法は辞書へ) |
| PATCH | /api/members/<id> | 役割・担当範囲・ゴール・調子 |
| PUT | /api/duties/<key> | 係の担当者 |
| POST | /api/duties/rotate | 進行役と記録係を交代 |
| POST / PATCH / DELETE | /api/agenda | 議題 |
| POST / DELETE | /api/notes | ミーティング中の記録 |
| POST | /api/meeting/start, /api/meeting/end | ミーティングの開始・終了 |
| GET | /api/similar?q= | 似た過去の解決例 |
| GET | /api/dict?q= | 辞書の検索 |
| GET | /api/hints/<id> | ブロッカーのヒント |
| POST | /api/hints/<id>/ai | Claudeに解決案を聞く |
| POST | /api/reset | サンプルデータに戻す |

## その他メモ
anthropic　flask 　pytest　dotenv　flask_sqlalchemy  が正しくインストールさえていないかも？