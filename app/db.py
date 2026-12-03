from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Iterable

from flask import current_app, g

MOVIE_COLUMNS = """
    tmdb_id, imdb_id, title, original_title, title_sort, year, release_date,
    runtime, overview, tagline, poster_path, vote_average, vote_count,
    popularity, original_language, director, cast_json, genres_json,
    keywords_json, countries_json, model_row
"""

MOVIE_COLUMNS_M = """
    m.tmdb_id, m.imdb_id, m.title, m.original_title, m.title_sort, m.year, m.release_date,
    m.runtime, m.overview, m.tagline, m.poster_path, m.vote_average, m.vote_count,
    m.popularity, m.original_language, m.director, m.cast_json, m.genres_json,
    m.keywords_json, m.countries_json, m.model_row
"""

SORTS = {
    "relevan": "bm25(movies_fts, 10.0, 6.0, 1.0, 4.0, 3.0) ASC, m.vote_count DESC",
    "rating": "(m.vote_average IS NULL) ASC, m.vote_average DESC, m.vote_count DESC",
    "baru": "(m.year IS NULL) ASC, m.year DESC, m.title_sort ASC",
    "lama": "(m.year IS NULL) ASC, m.year ASC, m.title_sort ASC",
    "judul": "m.title_sort ASC",
}

BROWSE_SORTS = {
    "rating": SORTS["rating"],
    "baru": SORTS["baru"],
    "lama": SORTS["lama"],
    "judul": SORTS["judul"],
}


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        connection = sqlite3.connect(current_app.config["DATABASE"])
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA query_only = ON")
        g.db = connection
    return g.db


def close_db(_exception: BaseException | None = None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)


def parse_movie(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    movie = dict(row)
    for key in ("cast", "genres", "keywords", "countries"):
        raw = movie.pop(f"{key}_json", None)
        if raw is None:
            movie[key] = []
            continue
        try:
            parsed = json.loads(raw)
            movie[key] = parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            movie[key] = []
    movie["tmdb_id"] = int(movie["tmdb_id"])
    if movie.get("vote_average") is not None:
        movie["vote_average"] = round(float(movie["vote_average"]), 1)
    movie["vote_count"] = int(movie.get("vote_count") or 0)
    movie["year"] = int(movie["year"]) if movie.get("year") is not None else None
    movie["runtime"] = int(movie["runtime"]) if movie.get("runtime") is not None else None
    movie["popularity"] = float(movie.get("popularity") or 0)
    return movie


def get_movie(tmdb_id: int) -> dict[str, Any] | None:
    row = get_db().execute(
        f"SELECT {MOVIE_COLUMNS} FROM movies WHERE tmdb_id = ?", (int(tmdb_id),)
    ).fetchone()
    return parse_movie(row) if row else None


def get_movies_by_ids(tmdb_ids: Iterable[int]) -> list[dict[str, Any]]:
    ids = [int(value) for value in tmdb_ids]
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    rows = get_db().execute(
        f"SELECT {MOVIE_COLUMNS} FROM movies WHERE tmdb_id IN ({placeholders})", ids
    ).fetchall()
    by_id = {int(row["tmdb_id"]): parse_movie(row) for row in rows}
    return [by_id[value] for value in ids if value in by_id]


def load_movies_for_model() -> dict[int, dict[str, Any]]:
    rows = get_db().execute(f"SELECT {MOVIE_COLUMNS} FROM movies").fetchall()
    return {int(row["tmdb_id"]): parse_movie(row) for row in rows}


def get_featured(picks: Iterable[str] = ()) -> dict[str, Any] | None:
    for title in picks:
        row = get_db().execute(
            f"""
            SELECT {MOVIE_COLUMNS} FROM movies
            WHERE lower(title) = lower(?) AND poster_path IS NOT NULL AND vote_count >= 200
            LIMIT 1
            """,
            (title,),
        ).fetchone()
        if row:
            return parse_movie(row)
    row = get_db().execute(
        f"""
        SELECT {MOVIE_COLUMNS} FROM movies
        WHERE vote_count >= 1000 AND vote_average IS NOT NULL AND poster_path IS NOT NULL
        ORDER BY vote_average DESC, vote_count DESC
        LIMIT 1
        """
    ).fetchone()
    return parse_movie(row) if row else None


def get_genre_rail(genre: str, limit: int = 6, min_votes: int = 100) -> list[dict[str, Any]]:
    rows = get_db().execute(
        f"""
        SELECT {MOVIE_COLUMNS_M} FROM movies m
        WHERE m.tmdb_id IN (SELECT tmdb_id FROM movie_genres WHERE genre = ?)
          AND m.vote_count >= ? AND m.poster_path IS NOT NULL
        ORDER BY m.vote_average DESC, m.vote_count DESC
        LIMIT ?
        """,
        (genre, int(min_votes), int(limit)),
    ).fetchall()
    return [parse_movie(row) for row in rows]


def get_filter_options() -> dict[str, Any]:
    genres = get_db().execute(
        "SELECT genre, COUNT(*) AS total FROM movie_genres GROUP BY genre ORDER BY total DESC, genre ASC"
    ).fetchall()
    decades = get_db().execute(
        """
        SELECT (year / 10) * 10 AS decade, COUNT(*) AS total
        FROM movies WHERE year IS NOT NULL
        GROUP BY decade ORDER BY decade DESC
        """
    ).fetchall()
    return {
        "genres": [{"name": row["genre"], "total": int(row["total"])} for row in genres],
        "decades": [{"value": int(row["decade"]), "total": int(row["total"])} for row in decades],
    }


def get_dataset_meta() -> dict[str, str]:
    rows = get_db().execute("SELECT key, value FROM meta").fetchall()
    return {row["key"]: row["value"] for row in rows}


def _fts_query(text: str) -> str | None:
    tokens = re.findall(r"[0-9A-Za-z\u00C0-\u024F]+", text)
    tokens = [token for token in tokens if len(token) >= 2 or token.isdigit()][:8]
    if not tokens:
        return None
    return " AND ".join(f'"{token}"*' for token in tokens)


def _like_pattern(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _filters_sql(genre: str | None, decade: int | None, alias: str = "m") -> tuple[list[str], list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if genre:
        clauses.append(
            f"EXISTS (SELECT 1 FROM movie_genres g WHERE g.tmdb_id = {alias}.tmdb_id AND g.genre = ?)"
        )
        params.append(genre)
    if decade is not None:
        clauses.append(f"{alias}.year BETWEEN ? AND ?")
        params.extend([decade, decade + 9])
    return clauses, params


def search_movies(
    query: str,
    genre: str | None = None,
    decade: int | None = None,
    sort: str = "relevan",
    page: int = 1,
    per_page: int = 18,
) -> dict[str, Any]:
    query = (query or "").strip()
    result: dict[str, Any] = {
        "items": [],
        "exact": [],
        "exact_total": 0,
        "total": 0,
        "page": max(1, page),
        "per_page": per_page,
        "pages": 0,
        "fallback": False,
        "query": query,
    }
    if not query:
        return result

    connection = get_db()
    filters, filter_params = _filters_sql(genre, decade)
    exact_where = ["(lower(m.title) = lower(?) OR lower(m.original_title) = lower(?))", *filters]
    exact_rows = connection.execute(
        f"SELECT {MOVIE_COLUMNS_M} FROM movies m WHERE {' AND '.join(exact_where)} "
        "ORDER BY m.vote_count DESC, m.year ASC",
        [query, query, *filter_params],
    ).fetchall()
    result["exact"] = [parse_movie(row) for row in exact_rows]
    result["exact_total"] = len(exact_rows)
    exact_ids = {movie["tmdb_id"] for movie in result["exact"]}

    fts = _fts_query(query)
    total = 0
    rows: list[sqlite3.Row] = []
    if fts:
        where = ["movies_fts MATCH ?", *filters]
        params = [fts, *filter_params]
        total = int(
            connection.execute(
                f"SELECT COUNT(*) FROM movies_fts JOIN movies m ON m.tmdb_id = movies_fts.rowid "
                f"WHERE {' AND '.join(where)}",
                params,
            ).fetchone()[0]
        )
        order = SORTS.get(sort, SORTS["relevan"])
        offset = (max(1, page) - 1) * per_page
        rows = connection.execute(
            f"""
            SELECT {MOVIE_COLUMNS_M} FROM movies_fts
            JOIN movies m ON m.tmdb_id = movies_fts.rowid
            WHERE {' AND '.join(where)}
            ORDER BY {order}
            LIMIT ? OFFSET ?
            """,
            [*params, per_page, offset],
        ).fetchall()

    if total == 0:
        pattern = _like_pattern(query)
        like_where = [
            "(m.title LIKE ? ESCAPE '\\' OR m.original_title LIKE ? ESCAPE '\\' "
            "OR m.director LIKE ? ESCAPE '\\' OR m.cast_json LIKE ? ESCAPE '\\')",
            *filters,
        ]
        params = [pattern, pattern, pattern, pattern, *filter_params]
        total = int(
            connection.execute(
                f"SELECT COUNT(*) FROM movies m WHERE {' AND '.join(like_where)}", params
            ).fetchone()[0]
        )
        order = BROWSE_SORTS.get(sort, BROWSE_SORTS["rating"])
        offset = (max(1, page) - 1) * per_page
        rows = connection.execute(
            f"SELECT {MOVIE_COLUMNS_M} FROM movies m WHERE {' AND '.join(like_where)} "
            f"ORDER BY {order} LIMIT ? OFFSET ?",
            [*params, per_page, offset],
        ).fetchall()
        result["fallback"] = total > 0

    items = [parse_movie(row) for row in rows]
    result["items"] = [movie for movie in items if movie["tmdb_id"] not in exact_ids]
    result["total"] = total
    result["pages"] = max(1, (total + per_page - 1) // per_page)
    return result


def browse_movies(
    genre: str | None = None,
    decade: int | None = None,
    sort: str = "rating",
    page: int = 1,
    per_page: int = 18,
) -> dict[str, Any]:
    connection = get_db()
    filters, params = _filters_sql(genre, decade)
    where = " AND ".join(filters) if filters else "1 = 1"
    total = int(
        connection.execute(f"SELECT COUNT(*) FROM movies m WHERE {where}", params).fetchone()[0]
    )
    order = BROWSE_SORTS.get(sort, BROWSE_SORTS["rating"])
    offset = (max(1, page) - 1) * per_page
    rows = connection.execute(
        f"SELECT {MOVIE_COLUMNS_M} FROM movies m WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?",
        [*params, per_page, offset],
    ).fetchall()
    return {
        "items": [parse_movie(row) for row in rows],
        "total": total,
        "page": max(1, page),
        "per_page": per_page,
        "pages": max(1, (total + per_page - 1) // per_page),
    }


def get_popular(limit: int = 6, exclude: Iterable[int] = ()) -> list[dict[str, Any]]:
    excluded = [int(value) for value in exclude]
    clause = ""
    params: list[Any] = []
    if excluded:
        clause = f"AND tmdb_id NOT IN ({','.join('?' for _ in excluded)})"
        params.extend(excluded)
    params.append(int(limit))
    rows = get_db().execute(
        f"""
        SELECT {MOVIE_COLUMNS} FROM movies
        WHERE vote_count >= 500 AND vote_average IS NOT NULL AND poster_path IS NOT NULL {clause}
        ORDER BY vote_average DESC, vote_count DESC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return [parse_movie(row) for row in rows]


def suggest_titles(query: str, limit: int = 8) -> list[dict[str, Any]]:
    query = (query or "").strip()
    if not query:
        return []
    connection = get_db()
    fts = _fts_query(query)
    rows: list[sqlite3.Row] = []
    if fts:
        rows = connection.execute(
            """
            SELECT m.tmdb_id, m.title, m.year, m.director
            FROM movies_fts JOIN movies m ON m.tmdb_id = movies_fts.rowid
            WHERE movies_fts MATCH ?
            ORDER BY bm25(movies_fts, 10.0, 6.0, 1.0, 4.0, 3.0) ASC, m.vote_count DESC
            LIMIT ?
            """,
            (fts, int(limit)),
        ).fetchall()
    if not rows:
        pattern = _like_pattern(query)
        rows = connection.execute(
            """
            SELECT tmdb_id, title, year, director FROM movies
            WHERE title LIKE ? ESCAPE '\\' OR original_title LIKE ? ESCAPE '\\'
            ORDER BY vote_count DESC LIMIT ?
            """,
            (pattern, pattern, int(limit)),
        ).fetchall()
    return [
        {
            "tmdb_id": int(row["tmdb_id"]),
            "title": row["title"],
            "year": int(row["year"]) if row["year"] is not None else None,
            "director": row["director"],
        }
        for row in rows
    ]
