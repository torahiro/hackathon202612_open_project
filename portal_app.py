# サイト全体の入口
#   /            → 入口ページ(ボタン3つ)
#   /finder/     → 開発(プログラミング)/ハッカソンを探す
#   /baton/      → 開発(バトン)
#   /showcase/   → 開発(継続)
import importlib.util
import sys
import traceback
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, render_template
from werkzeug.middleware.dispatcher import DispatcherMiddleware

BASE = Path(__file__).resolve().parent


def is_project_module(module):
    # 各「開発(…)」フォルダの中のファイルだけを対象にする(このファイル自身は除く)
    path = Path(getattr(module, "__file__", None) or "/")
    return BASE in path.parents and path.parent != BASE


def broken_app(url_prefix, error_text):
    # 読み込みに失敗したアプリの代わりに出す画面(ほかのアプリは動かし続ける)
    fallback = Flask("broken_" + url_prefix.strip("/"))

    @fallback.route("/", defaults={"path": ""})
    @fallback.route("/<path:path>")
    def show_error(path):
        return (
            f"<h1>{url_prefix} は今エラーで起動できていません</h1>"
            "<p>サーバーのターミナル(PythonAnywhere では Error log)を確認してください。</p>"
            '<p><a href="/">入口ページに戻る</a></p>',
            503,
        )

    print(f"[portal] {url_prefix} の読み込みに失敗しました\n{error_text}", file=sys.stderr)
    return fallback


def load_app(url_prefix, folder):
    try:
        return _load_app(url_prefix, folder)
    except Exception:
        return broken_app(url_prefix, traceback.format_exc())


def _load_app(url_prefix, folder):
    # 前に読み込んだアプリの extensions.py / models.py などと名前がぶつからないように、
    # リポジトリ内のモジュールをいったん外してから読み込む
    for name, module in list(sys.modules.items()):
        if is_project_module(module):
            del sys.modules[name]

    folder_path = BASE / folder
    sys.path.insert(0, str(folder_path))
    module_name = "app_" + url_prefix.strip("/")
    spec = importlib.util.spec_from_file_location(module_name, folder_path / "app.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(folder_path))

    flask_app = module.app
    # ログイン情報(Cookie)がアプリ同士で上書きし合わないように分ける
    flask_app.config["SESSION_COOKIE_NAME"] = "session_" + url_prefix.strip("/")
    flask_app.config["SESSION_COOKIE_PATH"] = url_prefix
    return flask_app


# 「探す」はバトンの部品を中で使うので最後に読み込む
apps = {
    "/showcase": load_app("/showcase", "開発(継続)"),
    "/baton": load_app("/baton", "開発(バトン)"),
    "/finder": load_app("/finder", "開発(プログラミング)/ハッカソンを探す"),
}

portal = Flask(__name__, template_folder="templates")


@portal.get("/")
def index():
    return render_template("portal.html")


dispatcher = DispatcherMiddleware(portal, apps)


def application(environ, start_response):
    # バトンの画面は JavaScript から「/api/...」に通信する。
    # どの画面から来た通信かを見て、そのアプリに届ける
    if environ.get("PATH_INFO", "").startswith("/api/"):
        page = urlparse(environ.get("HTTP_REFERER", "")).path
        for prefix, flask_app in apps.items():
            if page.startswith(prefix + "/"):
                return flask_app(environ, start_response)
    return dispatcher(environ, start_response)


if __name__ == "__main__":
    from werkzeug.serving import run_simple

    run_simple("127.0.0.1", 5000, application, use_reloader=True, use_debugger=True)