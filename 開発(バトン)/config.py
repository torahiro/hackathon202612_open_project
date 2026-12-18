"""アプリの設定。値は環境変数か .env ファイルで上書きできる"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv が入っていなくても動くようにする
    pass

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
SECRET_FILE = Path(BASE_DIR) / "instance" / ".flask-secret-key"


def _flag(name, default):
    return os.environ.get(name, default).lower() in ("1", "true", "yes", "on")


def _secret_key():
    configured = os.environ.get("SECRET_KEY")
    if configured:
        return configured
    SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        SECRET_FILE.touch(mode=0o600, exist_ok=True)
        if SECRET_FILE.stat().st_size == 0:
            SECRET_FILE.write_text(os.urandom(32).hex(), encoding="utf-8")
            SECRET_FILE.chmod(0o600)
        return SECRET_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return os.urandom(32).hex()


class Config:
    SECRET_KEY = _secret_key()
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = _flag("SESSION_COOKIE_SECURE", "0")
    WTF_CSRF_TIME_LIMIT = int(os.environ.get("WTF_CSRF_TIME_LIMIT", "3600"))

    # データベース(デフォルトは instance/baton.db のSQLite)
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "instance", "baton.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # 初回起動時にサンプルデータを入れるか
    SEED_SAMPLE = _flag("BATON_SEED_SAMPLE", "0")

    # 起動するアドレス。同じWi-Fiのメンバーにも見せるときは 0.0.0.0 にする
    HOST = os.environ.get("BATON_HOST", "127.0.0.1")
    PORT = int(os.environ.get("BATON_PORT", "5000"))
    DEBUG = _flag("BATON_DEBUG", "0")

    # Revive(継続開発アプリ)のURL。「Reviveに投稿」ボタンの行き先
    REVIVE_URL = os.environ.get("REVIVE_URL", "http://127.0.0.1:5001")

    # 「Claudeにもっと聞く」機能(APIキーがあるときだけ有効)
    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    ANTHROPIC_API_KEY = ""
    SEED_SAMPLE = True
