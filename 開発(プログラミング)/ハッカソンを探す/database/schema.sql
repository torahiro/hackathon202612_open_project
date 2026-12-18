PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            VARCHAR(100) NOT NULL,
    email           VARCHAR(255) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    bio             TEXT,
    skills          TEXT,
    github_url      VARCHAR(255),
    portfolio_url   VARCHAR(255),
    role            VARCHAR(30) NOT NULL DEFAULT 'participant',
    totp_secret     TEXT,
    totp_enabled    INTEGER NOT NULL DEFAULT 0,
    totp_last_counter INTEGER,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS Taikai (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    organizer_id    INTEGER,
    title           VARCHAR(200) NOT NULL,
    hizuke          VARCHAR(20) NOT NULL,
    zikann          VARCHAR(20) NOT NULL,
    demoday         VARCHAR(20) NOT NULL,
    event_format    VARCHAR(20),
    theme           VARCHAR(200),
    technologies    VARCHAR(500),
    has_prize       INTEGER NOT NULL DEFAULT 0,
    submission_deadline TEXT,
    is_published    INTEGER NOT NULL DEFAULT 1,
    syou            TEXT NOT NULL,
    taikai_ruuru    TEXT NOT NULL,
    gaiyou          TEXT NOT NULL,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (organizer_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS Taikaikizon (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           VARCHAR(200) NOT NULL,
    external_url    VARCHAR(500),
    created_by      INTEGER,
    hizuke          VARCHAR(20) NOT NULL,
    zikann          VARCHAR(20),
    demoday         VARCHAR(20),
    event_format    VARCHAR(20),
    theme           VARCHAR(200),
    technologies    VARCHAR(500),
    has_prize       INTEGER NOT NULL DEFAULT 0,
    syou            TEXT,
    taikai_ruuru    TEXT,
    gaiyou          TEXT NOT NULL,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS hackathon_prizes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    taikai_id       INTEGER NOT NULL,
    title           VARCHAR(100) NOT NULL,
    prize_type      VARCHAR(30) NOT NULL,
    amount          INTEGER DEFAULT 0,
    reward_detail   TEXT,
    winner_count    INTEGER DEFAULT 1,
    display_order   INTEGER DEFAULT 0,
    FOREIGN KEY (taikai_id) REFERENCES Taikai(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS teams (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    taikai_id       INTEGER,
    taikaikizon_id  INTEGER,
    name            VARCHAR(100) NOT NULL,
    description     TEXT,
    is_recruiting   INTEGER DEFAULT 0,
    recruiting_role VARCHAR(100),
    invite_code     VARCHAR(50) UNIQUE,
    created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (taikai_id) REFERENCES Taikai(id) ON DELETE CASCADE,
    FOREIGN KEY (taikaikizon_id) REFERENCES Taikaikizon(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS team_members (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id     INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    role        VARCHAR(50) NOT NULL,
    part        VARCHAR(50),
    status      VARCHAR(20) DEFAULT 'joined',
    joined_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (team_id, user_id),
    FOREIGN KEY (team_id) REFERENCES teams(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS entries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    taikai_id       INTEGER NOT NULL,
    entry_category  VARCHAR(20) NOT NULL,
    user_id         INTEGER,
    team_id         INTEGER,
    division        VARCHAR(50) DEFAULT 'general',
    status          VARCHAR(20) DEFAULT 'applied',
    motivation      TEXT,
    applied_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (taikai_id) REFERENCES Taikai(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (team_id) REFERENCES teams(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS submissions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    taikai_id       INTEGER NOT NULL,
    entry_id        INTEGER NOT NULL UNIQUE,
    product_title   VARCHAR(200) NOT NULL,
    summary         TEXT NOT NULL,
    repo_url        VARCHAR(500),
    demo_url        VARCHAR(500),
    slide_url       VARCHAR(500),
    video_url       VARCHAR(500),
    is_public       INTEGER NOT NULL DEFAULT 0,
    submitted_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (taikai_id) REFERENCES Taikai(id) ON DELETE CASCADE,
    FOREIGN KEY (entry_id) REFERENCES entries(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS prize_winners (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    prize_id        INTEGER NOT NULL,
    submission_id   INTEGER NOT NULL,
    comment         TEXT,
    awarded_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (prize_id, submission_id),
    FOREIGN KEY (prize_id) REFERENCES hackathon_prizes(id) ON DELETE CASCADE,
    FOREIGN KEY (submission_id) REFERENCES submissions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS totp_recovery_codes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    code_hash   VARCHAR(255) NOT NULL,
    used_at     DATETIME,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS taikai_judges (
    taikai_id   INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    assigned_by INTEGER NOT NULL,
    assigned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (taikai_id, user_id),
    FOREIGN KEY (taikai_id) REFERENCES Taikai(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (assigned_by) REFERENCES users(id) ON DELETE CASCADE
);
