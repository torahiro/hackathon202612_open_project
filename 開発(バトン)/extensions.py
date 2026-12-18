"""アプリ全体で共有する拡張機能(循環importを防ぐために分けている)"""
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
