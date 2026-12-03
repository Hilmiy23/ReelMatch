from __future__ import annotations

from typing import Any

from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    render_template,
    request,
)

from app import db
from app.db import (
    browse_movies,
    get_dataset_meta,
    get_featured,
    get_filter_options,
    get_genre_rail,
    get_movie,
    get_popular,
    search_movies,
    suggest_titles,
)

bp = Blueprint("main", __name__)

FIELD_LABELS = {
    "genres": "Genre",
    "keywords": "Kata kunci",
    "cast": "Pemain",
    "director": "Sutradara",
    "overview": "Sinopsis",
}


def _int_arg(name: str, default: int, minimum: int = 1, maximum: int = 10_000) -> int:
    try:
        value = int(request.args.get(name, default))
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


def _decade_arg() -> int | None:
    raw = (request.args.get("dekade") or "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        return None
    return value if 1870 <= value <= 2030 else None


def _recommender():
    return current_app.extensions.get("recommender")


def _page_numbers(page: int, pages: int) -> list[int | None]:
    if pages <= 7:
        return list(range(1, pages + 1))
    values = {1, 2, pages - 1, pages, page - 1, page, page + 1}
    ordered = sorted(value for value in values if 1 <= value <= pages)
    result: list[int | None] = []
    previous = 0
    for value in ordered:
        if previous and value - previous > 1:
            result.append(None)
        result.append(value)
        previous = value
    return result


def _rail_items(exclude: set[int]) -> list[dict[str, Any]]:
    rails = []
    for genre in current_app.config["HOME_RAILS"]:
        items = [movie for movie in get_genre_rail(genre, limit=7) if movie["tmdb_id"] not in exclude][:6]
        if items:
            rails.append({"genre": genre, "movies": items})
    return rails


@bp.route("/")
def home():
    featured = get_featured(current_app.config["FEATURED_PICKS"])
    exclude = {featured["tmdb_id"]} if featured else set()
    rails = _rail_items(exclude)
    filters = get_filter_options()
    stats = current_app.extensions.get("dataset_stats", {})
    return render_template(
        "home.html",
        featured=featured,
        rails=rails,
        genres=filters["genres"][:12],
        stats=stats,
        page_title=None,
        page_description=current_app.config["SITE_DESCRIPTION"],
    )


@bp.route("/cari")
def search():
    query = (request.args.get("q") or "").strip()
    genre = (request.args.get("genre") or "").strip() or None
    decade = _decade_arg()
    sort = (request.args.get("urut") or "relevan").strip()
    if sort not in db.SORTS:
        sort = "relevan"
    page = _int_arg("halaman", 1)
    per_page = int(current_app.config["PER_PAGE"])

    results = search_movies(
        query,
        genre=genre,
        decade=decade,
        sort=sort,
        page=page,
        per_page=per_page,
    )
    filters = get_filter_options()
    popular = get_popular(limit=6) if not query else []
    return render_template(
        "search.html",
        results=results,
        query=query,
        genre=genre,
        decade=decade,
        sort=sort,
        filters=filters,
        page_numbers=_page_numbers(results["page"], results["pages"]),
        popular=popular,
        page_title=f"Cari: {query}" if query else "Cari film",
        page_description="Cari film berdasarkan judul, sutradara, atau pemain.",
    )


@bp.route("/jelajah")
def browse():
    genre = (request.args.get("genre") or "").strip() or None
    decade = _decade_arg()
    sort = (request.args.get("urut") or "rating").strip()
    if sort not in db.BROWSE_SORTS:
        sort = "rating"
    page = _int_arg("halaman", 1)
    per_page = int(current_app.config["PER_PAGE"])
    results = browse_movies(
        genre=genre, decade=decade, sort=sort, page=page, per_page=per_page
    )
    filters = get_filter_options()
    return render_template(
        "browse.html",
        results=results,
        genre=genre,
        decade=decade,
        sort=sort,
        filters=filters,
        page_numbers=_page_numbers(results["page"], results["pages"]),
        page_title="Jelajah katalog",
        page_description="Telusuri katalog film berdasarkan genre dan dekade.",
    )


@bp.route("/film/<int:tmdb_id>")
def movie_detail(tmdb_id: int):
    movie = get_movie(tmdb_id)
    if movie is None:
        abort(404)

    recommender = _recommender()
    recommendations: list[dict[str, Any]] = []
    breakdown: list[dict[str, Any]] = []
    breakdowns: dict[int, list[dict[str, Any]]] = {}
    if recommender is not None and movie.get("model_row") is not None:
        recommendations = recommender.recommend(tmdb_id, limit=8)
        for item in recommendations:
            contributions = item.get("contributions", {})
            breakdowns[item["tmdb_id"]] = [
                {
                    "label": FIELD_LABELS.get(field, field.title()),
                    "value": round(float(value) * 100, 1),
                }
                for field, value in sorted(
                    contributions.items(), key=lambda pair: pair[1], reverse=True
                )
                if float(value) >= 0.005
            ]
        if recommendations:
            breakdown = breakdowns.get(recommendations[0]["tmdb_id"], [])

    return render_template(
        "movie.html",
        movie=movie,
        recommendations=recommendations,
        breakdown=breakdown,
        breakdowns=breakdowns,
        page_title=f"{movie['title']} ({movie['year']})" if movie.get("year") else movie["title"],
        page_description=(movie.get("overview") or current_app.config["SITE_DESCRIPTION"])[:180],
        page_image=movie.get("poster_path"),
    )


@bp.route("/tentang")
def about():
    stats = current_app.extensions.get("dataset_stats", {})
    model_stats = current_app.extensions.get("model_stats", {})
    evaluation = current_app.extensions.get("evaluation", {})
    filters = get_filter_options()
    return render_template(
        "about.html",
        stats=stats,
        model_stats=model_stats,
        evaluation=evaluation,
        filters=filters,
        page_title="Cara kerja",
        page_description=(
            "Penjelasan metode content-based filtering, pembobotan fitur, "
            "dataset, evaluasi, dan atribusi."
        ),
    )


@bp.route("/api/cari")
def api_search():
    query = (request.args.get("q") or "").strip()
    if not query:
        return jsonify({"error": "Parameter q wajib diisi."}), 400
    limit = _int_arg("limit", 8, maximum=20)
    genre = (request.args.get("genre") or "").strip() or None
    decade = _decade_arg()
    results = search_movies(query, genre=genre, decade=decade, page=1, per_page=limit)
    items = results["exact"] + results["items"]
    seen: set[int] = set()
    payload = []
    for movie in items:
        if movie["tmdb_id"] in seen:
            continue
        seen.add(movie["tmdb_id"])
        payload.append(
            {
                "tmdb_id": movie["tmdb_id"],
                "title": movie["title"],
                "year": movie["year"],
                "director": movie["director"],
                "genres": movie["genres"],
                "poster_path": movie["poster_path"],
            }
        )
        if len(payload) >= limit:
            break
    return jsonify({"query": query, "count": results["total"], "results": payload})


@bp.route("/api/saran")
def api_suggest():
    query = (request.args.get("q") or "").strip()
    limit = _int_arg("limit", 8, maximum=12)
    return jsonify({"query": query, "results": suggest_titles(query, limit=limit)})


@bp.route("/api/film/<int:tmdb_id>")
def api_movie(tmdb_id: int):
    movie = get_movie(tmdb_id)
    if movie is None:
        return jsonify({"error": "Film tidak ditemukan."}), 404
    return jsonify(movie)


@bp.route("/api/rekomendasi/<int:tmdb_id>")
def api_recommend(tmdb_id: int):
    recommender = _recommender()
    if recommender is None:
        return jsonify({"error": "Model belum tersedia."}), 503
    if get_movie(tmdb_id) is None:
        return jsonify({"error": "Film tidak ditemukan."}), 404
    limit = _int_arg("limit", 8, maximum=20)
    results = recommender.recommend(tmdb_id, limit=limit)
    payload = [
        {
            "tmdb_id": item["tmdb_id"],
            "title": item["title"],
            "year": item["year"],
            "score": item["score"],
            "score_pct": item["score_pct"],
            "reasons": item["reasons"],
            "contributions": item["contributions"],
        }
        for item in results
    ]
    return jsonify({"tmdb_id": tmdb_id, "count": len(payload), "results": payload})


@bp.route("/api/statistik")
def api_stats():
    stats = current_app.extensions.get("dataset_stats", {})
    model_stats = current_app.extensions.get("model_stats", {})
    evaluation = current_app.extensions.get("evaluation", {})
    recommender = _recommender()
    return jsonify(
        {
            "dataset": {
                "films": stats.get("kept"),
                "year_min": stats.get("year_min"),
                "year_max": stats.get("year_max"),
                "poster_coverage": stats.get("poster_coverage"),
                "genres": stats.get("genres"),
                "languages": stats.get("languages"),
            },
            "model": recommender.model_info() if recommender else model_stats,
            "evaluation": evaluation,
        }
    )


@bp.app_errorhandler(404)
def not_found(_error):
    return (
        render_template(
            "404.html",
            page_title="Halaman tidak ditemukan",
            page_description="Alamat yang dibuka tidak ada di ReelMatch.",
        ),
        404,
    )


@bp.app_errorhandler(500)
def server_error(_error):
    return (
        render_template(
            "500.html",
            page_title="Ada yang gagal dimuat",
            page_description="ReelMatch gagal memuat halaman ini.",
        ),
        500,
    )
