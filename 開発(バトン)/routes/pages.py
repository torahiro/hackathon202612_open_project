"""画面(HTML)を返すルート"""
from flask import Blueprint, render_template
from flask_wtf.csrf import generate_csrf

bp = Blueprint("pages", __name__)


@bp.get("/")
def index():
    return render_template("index.html", baton_csrf_token=generate_csrf())
