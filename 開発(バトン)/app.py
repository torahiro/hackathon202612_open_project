"""バトン:チーム開発の打ち合わせと引き継ぎを支えるwebアプリ

起動方法:
    python app.py
ブラウザで http://127.0.0.1:5000 を開く
"""
import os

from flask import Flask
from sqlalchemy import inspect

from config import Config
from extensions import db
from routes import register_blueprints
from seed import seed_if_empty


def create_app(config_class=Config):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class)

    # SQLiteのファイルを置く instance/ フォルダを用意する
    os.makedirs(app.instance_path, exist_ok=True)

    db.init_app(app)
    register_blueprints(app)

    with app.app_context():
        db.create_all()
        add_missing_columns()
        if app.config.get("SEED_SAMPLE", True):
            seed_if_empty()

    return app

def add_missing_columns():
    """前に作った baton.db に、あとから増えた列(workspace_id など)を足す"""
    inspector = inspect(db.engine)
    for table in db.metadata.sorted_tables:
        existing = {column["name"] for column in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name not in existing:
                column_type = column.type.compile(db.engine.dialect)
                with db.engine.begin() as connection:
                    connection.exec_driver_sql(
                        f"ALTER TABLE {table.name} ADD COLUMN {column.name} {column_type}"
                    )

app = create_app()


if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=app.config["DEBUG"],
    )
