from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from flask import Flask, current_app, request, url_for

from app import db
from app.config import BASE_DIR, Config
from app.db import load_movies_for_model
from app.services.recommender import Recommender


def _read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def _load_recommender(app: Flask) -> Recommender | None:
    database = Path(app.config["DATABASE"])
    model_dir = Path(app.config["MODEL_DIR"])
    if not database.exists() or not (model_dir / "feature_space.json").exists():
        return None
    with app.app_context():
        movies = load_movies_for_model()
    return Recommender.load(
        model_dir,
        movies,
        min_vote_count=int(app.config["MIN_VOTE_COUNT"]),
        min_score=float(app.config["MIN_SCORE"]),
    )


def _format_int(value: Any) -> str:
    try:
        return f"{int(value):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "0"


def _format_runtime(value: Any) -> str:
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        return ""
    if minutes <= 0:
        return ""
    hours, remainder = divmod(minutes, 60)
    if hours and remainder:
        return f"{hours}j {remainder}m"
    if hours:
        return f"{hours}j"
    return f"{remainder}m"


def _format_decimal(value: Any, decimals: int = 1) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    text = f"{number:.{decimals}f}".rstrip("0").rstrip(".")
    return (text or "0").replace(".", ",")


def _format_pct(value: Any, decimals: int = 2) -> str:
    try:
        number = float(value) * 100
    except (TypeError, ValueError):
        return "Tidak tersedia"
    return f"{number:.{decimals}f}".replace(".", ",") + "%"


def _poster_url(path: Any, size: str = "w342") -> str | None:
    if not path:
        return None
    text = str(path).strip()
    if not text.startswith("/") or ".." in text:
        return None
    base = current_app.config["TMDB_IMAGE_BASE"].rstrip("/")
    return f"{base}/{size}{text}"


def _poster_srcset(path: Any) -> str:
    if not path:
        return ""
    return ", ".join(
        f"{_poster_url(path, size)} {width}w"
        for size, width in (("w185", 185), ("w342", 342), ("w500", 500))
    )


def _initials(title: Any) -> str:
    words = [word for word in str(title or "").split() if word[:1].isalnum()]
    if not words:
        return "RM"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[-1][0]).upper()


def _format_date(value: Any) -> str:
    if not value:
        return ""
    try:
        parsed = datetime.strptime(str(value), "%Y-%m-%d")
    except ValueError:
        return str(value)
    months = (
        "Januari",
        "Februari",
        "Maret",
        "April",
        "Mei",
        "Juni",
        "Juli",
        "Agustus",
        "September",
        "Oktober",
        "November",
        "Desember",
    )
    return f"{parsed.day} {months[parsed.month - 1]} {parsed.year}"


def register_template_helpers(app: Flask) -> None:
    app.jinja_env.filters["poster_url"] = _poster_url
    app.jinja_env.filters["poster_srcset"] = _poster_srcset
    app.jinja_env.filters["initials"] = _initials
    app.jinja_env.filters["format_int"] = _format_int
    app.jinja_env.filters["decimal_id"] = _format_decimal
    app.jinja_env.filters["pct"] = _format_pct
    app.jinja_env.filters["runtime_text"] = _format_runtime
    app.jinja_env.filters["date_id"] = _format_date

    @app.context_processor
    def inject_globals() -> dict[str, Any]:
        def query_url(**updates: Any) -> str:
            args = request.args.to_dict(flat=True)
            for key, value in updates.items():
                if value is None or value == "":
                    args.pop(key, None)
                else:
                    args[key] = str(value)
            if request.endpoint is None:
                return request.path
            return url_for(request.endpoint, **args)

        dataset = app.extensions.get("dataset_stats", {})
        return {
            "site": {
                "name": app.config["SITE_NAME"],
                "tagline": app.config["SITE_TAGLINE"],
                "description": app.config["SITE_DESCRIPTION"],
                "tmdb_url": app.config["TMDB_URL"],
                "tmdb_attribution": app.config["TMDB_ATTRIBUTION"],
                "dataset_url": app.config["DATASET_URL"],
                "movielens_url": app.config["MOVIELENS_URL"],
            },
            "dataset_meta": dataset,
            "model_ready": app.extensions.get("recommender") is not None,
            "query_url": query_url,
        }


def _image_origin(app: Flask) -> str:
    parts = urlsplit(str(app.config["TMDB_IMAGE_BASE"]))
    if parts.scheme in {"http", "https"} and parts.netloc:
        return f"{parts.scheme}://{parts.netloc}"
    return "'self'"


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    register_template_helpers(app)

    from app.routes import bp

    app.register_blueprint(bp)

    artifacts = Path(app.config["ARTIFACTS_DIR"])
    app.extensions["dataset_stats"] = _read_json(artifacts / "dataset_stats.json")
    app.extensions["model_stats"] = _read_json(artifacts / "model_stats.json")
    app.extensions["evaluation"] = _read_json(artifacts / "evaluation.json")
    app.extensions["recommender"] = _load_recommender(app)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), camera=(), microphone=()"
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; "
            f"img-src 'self' {_image_origin(app)} data:; "
            "style-src 'self'; "
            "script-src 'self'; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "base-uri 'none'; "
            "form-action 'self'; "
            "frame-ancestors 'none'",
        )
        return response

    return app
