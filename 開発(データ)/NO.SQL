PRAGMA foreign_keys = ON;
DROP TABLE IF EXISTS prize_winners;
DROP TABLE IF EXISTS submissions;
DROP TABLE IF EXISTS entries;
DROP TABLE IF EXISTS team_members;
DROP TABLE IF EXISTS teams;
DROP TABLE IF EXISTS hackathon_prizes;
DROP TABLE IF EXISTS Taikai;
DROP TABLE IF EXISTS Taikaikizon;
DROP TABLE IF EXISTS users;

-- 1. ユーザー情報テーブル
-- 参加者・主催者・審査員など全ユーザーのプロフィールとスキルを管理する
CREATE TABLE users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT, -- ユーザーを一意に識別するID
    name            VARCHAR(100) NOT NULL,           -- 表示名・ユーザー名
    email           VARCHAR(255) NOT NULL UNIQUE,    -- ログイン・連絡用メールアドレス（重複不可）
    password_hash   VARCHAR(255) NOT NULL,           -- ハッシュ化したパスワード（平文保存しない）
    bio             TEXT,                            -- 自己紹介文
    skills          TEXT,                            -- 保有スキル（JSON文字列例: '["Python", "React", "UI/UX"]'）
    github_url      VARCHAR(255),                    -- GitHubプロフィールURL
    portfolio_url   VARCHAR(255),                    -- ポートフォリオサイトURL
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP, -- アカウント作成日時
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP  -- 最終更新日時（アプリ側またはトリガーで更新）
);

-- 2. 主催ハッカソンテーブル（アプリ内運営）
-- アプリ側で募集・進行・審査を行う自社/主催イベント情報を管理する
CREATE TABLE Taikai (
    id              INTEGER PRIMARY KEY AUTOINCREMENT, -- 主催大会ID
    organizer_id    INTEGER,                         -- 主催者となるユーザーのID（任意で紐づけ）
    title           VARCHAR(200) NOT NULL,           -- ハッカソン名
    hizuke          VARCHAR(20) NOT NULL,            -- キックオフ日（例: "2026-12-20"）
    zikann          VARCHAR(20) NOT NULL,            -- キックオフ時間（例: "10:00"）
    demoday         VARCHAR(20) NOT NULL,            -- 発表日・デモデイ日程（例: "2026-12-22"）
    syou            TEXT NOT NULL,                   -- 賞の内容・賞金・参加特典
    taikai_ruuru    TEXT NOT NULL,                   -- 大会ルール・参加条件・注意事項（ハイフンを避けて記述）
    gaiyou          TEXT NOT NULL,                   -- 大会概要・テーマ・目的
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP, -- 登録日時
    FOREIGN KEY (organizer_id) REFERENCES users(id) ON DELETE SET NULL
);

-- 3. 外部ハッカソンテーブル（既存イベント検索・掲載用）
-- 外部で開催されるハッカソン情報を掲載・検索対象にするためのテーブル

CREATE TABLE Taikaikizon (
    id              INTEGER PRIMARY KEY AUTOINCREMENT, -- 外部大会ID
    title           VARCHAR(200) NOT NULL,           -- 外部ハッカソン名
    external_url    VARCHAR(500),                    -- 外部ハッカソンの公式ページURL
    hizuke          VARCHAR(20) NOT NULL,            -- キックオフ日・開催開始日
    zikann          VARCHAR(20),                     -- キックオフ時間・開始時刻
    demoday         VARCHAR(20),                     -- 発表日・結果発表日
    syou            TEXT,                            -- 賞金・特典情報（不明・なしの場合はNULL可）
    taikai_ruuru    TEXT,                            -- 参加ルール・応募要件
    gaiyou          TEXT NOT NULL,                   -- 大会概要
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP -- 掲載登録日時
);

-- 4. 賞・特典マスタテーブル
-- 主催ハッカソン（Taikai）ごとに複数の賞や特典を設定するためのテーブル
CREATE TABLE hackathon_prizes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT, -- 賞ID
    taikai_id       INTEGER NOT NULL,                -- 対象の主催ハッカソンID（Taikai.idを参照）
    title           VARCHAR(100) NOT NULL,           -- 賞の名称（例: "最優秀賞", "UI/UX賞", "スポンサー賞"）
    prize_type      VARCHAR(30) NOT NULL,            -- 報酬種別（'cash': 賞金 / 'gift': ギフト券 / 'perk': 特典・パス等）
    amount          INTEGER DEFAULT 0,               -- 賞金額・数量（特典のみの場合は0）
    reward_detail   TEXT,                            -- 賞品・特典の詳細説明（例: "賞金5万円 + メンター相談枠"）
    winner_count    INTEGER DEFAULT 1,               -- 受賞枠数（何チーム/何名に授与するか）
    display_order   INTEGER DEFAULT 0,               -- 画面表示順
    FOREIGN KEY (taikai_id) REFERENCES Taikai(id) ON DELETE CASCADE
);

-- 5. チーム情報テーブル
-- ハッカソンに参加するチームと、メンバー募集状態を管理する
CREATE TABLE teams (
    id              INTEGER PRIMARY KEY AUTOINCREMENT, -- チームID
    taikai_id       INTEGER,                         -- 主催ハッカソンに紐づく場合のID（Taikai.idを参照）
    taikaikizon_id  INTEGER,                         -- 外部ハッカソン向けに組む場合のID（Taikaikizon.idを参照）
    name            VARCHAR(100) NOT NULL,           -- チーム名
    description     TEXT,                            -- チームの方針・作りたいプロダクトの概要
    is_recruiting   INTEGER DEFAULT 0,               -- メンバー募集中フラグ（0: 募集終了 / 1: 募集中）
    recruiting_role VARCHAR(100),                    -- 募集中の役割（例: "フロントエンド1名、デザイナー1名"）
    invite_code     VARCHAR(50) UNIQUE,              -- チーム招待用コード・URL識別子
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP, -- チーム作成日時
    FOREIGN KEY (taikai_id) REFERENCES Taikai(id) ON DELETE CASCADE,
    FOREIGN KEY (taikaikizon_id) REFERENCES Taikaikizon(id) ON DELETE CASCADE
);

-- 6. チームメンバーテーブル
-- どのユーザーがどのチームに所属し、どんな役割を担っているかを管理する
CREATE TABLE team_members (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,     -- 所属レコードID
    team_id     INTEGER NOT NULL,                    -- 所属先チームID
    user_id     INTEGER NOT NULL,                    -- メンバーのユーザーID
    role        VARCHAR(50) NOT NULL,                -- チーム内権限（'leader': リーダー / 'member': 一般メンバー）
    part        VARCHAR(50),                         -- 担当パート（例: "Backend", "Frontend", "Design", "PM"）
    status      VARCHAR(20) DEFAULT 'joined',        -- 参加状態（'invited': 招待中 / 'requested': 加入申請中 / 'joined': 参加確定）
    joined_at   DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 参加・登録日時
    UNIQUE (team_id, user_id),                       -- 同一チームへの重複登録を防止
    FOREIGN KEY (team_id) REFERENCES teams(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- 7. エントリー受付テーブル
-- 個人エントリーとチームエントリーの両方を一元管理する
CREATE TABLE entries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT, -- エントリーID
    taikai_id       INTEGER NOT NULL,                -- エントリー対象の主催ハッカソンID
    entry_category  VARCHAR(20) NOT NULL,            -- 申込区分（'individual': 個人 / 'team': チーム）
    user_id         INTEGER,                         -- 個人エントリー時の申込者ユーザーID
    team_id         INTEGER,                         -- チームエントリー時の対象チームID
    division        VARCHAR(50) DEFAULT 'general',   -- 参加枠（例: 'general': 一般 / 'student': 学生 / 'beginner': 初心者）
    status          VARCHAR(20) DEFAULT 'applied',   -- 選考・受付状況（'applied': 申込済 / 'approved': 承認 / 'waitlist': キャンセル待ち / 'canceled': 取消）
    motivation      TEXT,                            -- 意気込み・事前アンケート回答
    applied_at      DATETIME DEFAULT CURRENT_TIMESTAMP, -- エントリー日時
    FOREIGN KEY (taikai_id) REFERENCES Taikai(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (team_id) REFERENCES teams(id) ON DELETE SET NULL
);

-- 8. 成果物提出テーブル
-- 各エントリー（個人またはチーム）が提出した制作物情報を管理する
CREATE TABLE submissions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT, -- 提出物ID
    taikai_id       INTEGER NOT NULL,                -- 対象の主催ハッカソンID
    entry_id        INTEGER NOT NULL UNIQUE,         -- 提出元エントリーID（1エントリーにつき1提出に制限）
    product_title   VARCHAR(200) NOT NULL,           -- 制作物・プロダクト名
    summary         TEXT NOT NULL,                   -- 制作物の概要・アピールポイント
    repo_url        VARCHAR(500),                    -- GitHubなどのソースコードリポジトリURL
    demo_url        VARCHAR(500),                    -- 動くデモサイト・アプリのURL
    slide_url       VARCHAR(500),                    -- 発表スライドURL
    video_url       VARCHAR(500),                    -- 紹介動画・デモ動画URL
    submitted_at    DATETIME DEFAULT CURRENT_TIMESTAMP, -- 提出日時
    FOREIGN KEY (taikai_id) REFERENCES Taikai(id) ON DELETE CASCADE,
    FOREIGN KEY (entry_id) REFERENCES entries(id) ON DELETE CASCADE
);

-- 9. 受賞結果テーブル
-- 設定した賞（hackathon_prizes）に対して、どの提出物（submissions）が受賞したかを記録する
CREATE TABLE prize_winners (
    id              INTEGER PRIMARY KEY AUTOINCREMENT, -- 受賞レコードID
    prize_id        INTEGER NOT NULL,                -- 受賞した賞のID
    submission_id   INTEGER NOT NULL,                -- 受賞した成果物のID
    comment         TEXT,                            -- 審査員コメント・講評
    awarded_at      DATETIME DEFAULT CURRENT_TIMESTAMP, -- 受賞登録日時
    UNIQUE (prize_id, submission_id),                -- 同一賞への同一成果物の重複登録を防止
    FOREIGN KEY (prize_id) REFERENCES hackathon_prizes(id) ON DELETE CASCADE,
    FOREIGN KEY (submission_id) REFERENCES submissions(id) ON DELETE CASCADE
);