"""Clean the raw datasets and build the SQLite catalog.

Run from the project root:
    .venv\\Scripts\\python.exe pipelines/build_dataset.py
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
ARTIFACTS_DIR = ROOT / "artifacts"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE movies (
    tmdb_id INTEGER PRIMARY KEY,
    imdb_id TEXT,
    title TEXT NOT NULL,
    original_title TEXT,
    title_sort TEXT NOT NULL,
    year INTEGER,
    release_date TEXT,
    runtime INTEGER,
    overview TEXT,
    tagline TEXT,
    poster_path TEXT,
    vote_average REAL,
    vote_count INTEGER NOT NULL DEFAULT 0,
    popularity REAL,
    original_language TEXT,
    director TEXT,
    cast_json TEXT NOT NULL DEFAULT '[]',
    genres_json TEXT NOT NULL DEFAULT '[]',
    keywords_json TEXT NOT NULL DEFAULT '[]',
    countries_json TEXT NOT NULL DEFAULT '[]',
    model_row INTEGER
);

CREATE TABLE movie_genres (
    tmdb_id INTEGER NOT NULL REFERENCES movies(tmdb_id) ON DELETE CASCADE,
    genre TEXT NOT NULL,
    PRIMARY KEY (tmdb_id, genre)
);

CREATE TABLE movie_keywords (
    tmdb_id INTEGER NOT NULL REFERENCES movies(tmdb_id) ON DELETE CASCADE,
    keyword TEXT NOT NULL,
    PRIMARY KEY (tmdb_id, keyword)
);

CREATE VIRTUAL TABLE movies_fts USING fts5(
    title,
    original_title,
    overview,
    director,
    cast_text,
    content='movies',
    content_rowid='tmdb_id',
    tokenize="unicode61 remove_diacritics 2"
);

CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX idx_movies_year ON movies(year);
CREATE INDEX idx_movies_rating ON movies(vote_average DESC, vote_count DESC);
CREATE INDEX idx_movies_popularity ON movies(popularity DESC);
CREATE INDEX idx_movies_title_sort ON movies(title_sort);
CREATE INDEX idx_movie_genres_genre ON movie_genres(genre);
"""


def parse_objects(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, str) or not value.strip():
        return []
    text = value.strip()
    try:
        parsed = json.loads(text)
    except (TypeError, ValueError):
        try:
            parsed = ast.literal_eval(text)
        except (SyntaxError, ValueError):
            return []
    if isinstance(parsed, dict):
        return [parsed]
    if not isinstance(parsed, list):
        return []
    return [item for item in parsed if isinstance(item, dict)]


def names(value: Any) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in parse_objects(value):
        name = str(item.get("name") or "").strip()
        if name and name not in seen:
            seen.add(name)
            result.append(name)
    return result


def directors(value: Any) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for item in parse_objects(value):
        if str(item.get("job") or "").strip().lower() != "director":
            continue
        name = str(item.get("name") or "").strip()
        if name and name not in seen:
            seen.add(name)
            result.append(name)
    return result


def clean_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None
    return re.sub(r"\s+", " ", text)


def clean_poster(value: Any) -> str | None:
    text = clean_text(value)
    if not text:
        return None
    if text.startswith("http://") or text.startswith("https://"):
        match = re.search(r"/t/p/[^/]+(/.*)$", text)
        return match.group(1) if match else None
    if not text.startswith("/"):
        text = "/" + text
    return text


def parse_year(value: Any) -> int | None:
    text = clean_text(value)
    if not text:
        return None
    match = re.search(r"(18|19|20)\d{2}", text)
    if not match:
        return None
    year = int(match.group(0))
    return year if 1870 <= year <= 2030 else None


def parse_date(value: Any) -> str | None:
    text = clean_text(value)
    if not text:
        return None
    parsed = pd.to_datetime(text, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.strftime("%Y-%m-%d")


def to_int(value: Any) -> int | None:
    try:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return None
        number = int(float(value))
        return number if number >= 0 else None
    except (TypeError, ValueError):
        return None


def to_float(value: Any) -> float | None:
    try:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return None
        number = float(value)
        return number if number >= 0 else None
    except (TypeError, ValueError):
        return None


def title_sort_key(title: str) -> str:
    folded = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii").lower()
    for article in ("the ", "a ", "an ", "el ", "la ", "le ", "les ", "los ", "las "):
        if folded.startswith(article):
            folded = folded[len(article) :]
            break
    folded = re.sub(r"[^a-z0-9 ]+", " ", folded)
    return re.sub(r"\s+", " ", folded).strip() or title.lower()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def poster_lookup() -> tuple[dict[int, str], int, str]:
    refreshed = RAW_DIR / "poster_paths.csv"
    if refreshed.exists():
        frame = pd.read_csv(refreshed, dtype={"tmdb_id": str, "poster_path": str})
        frame["tmdb_id"] = pd.to_numeric(frame["tmdb_id"], errors="coerce")
        frame = frame.dropna(subset=["tmdb_id"])
        frame["tmdb_id"] = frame["tmdb_id"].astype("int64")
        frame["poster_path"] = frame["poster_path"].map(clean_poster)
        frame = frame.dropna(subset=["poster_path"]).drop_duplicates("tmdb_id", keep="first")
        return dict(zip(frame["tmdb_id"], frame["poster_path"])), len(frame), refreshed.name

    path = RAW_DIR / "movies_metadata.csv"
    frame = pd.read_csv(
        path,
        usecols=["id", "poster_path"],
        dtype={"id": str, "poster_path": str},
        low_memory=False,
        on_bad_lines="skip",
    )
    ids = pd.to_numeric(frame["id"], errors="coerce")
    frame = frame.assign(tmdb_id=ids).dropna(subset=["tmdb_id"])
    frame["tmdb_id"] = frame["tmdb_id"].astype("int64")
    frame["poster_path"] = frame["poster_path"].map(clean_poster)
    frame = frame.dropna(subset=["poster_path"]).drop_duplicates("tmdb_id", keep="first")
    return dict(zip(frame["tmdb_id"], frame["poster_path"])), len(frame), path.name


def imdb_lookup() -> dict[int, str]:
    path = RAW_DIR / "ml-latest-small" / "links.csv"
    if not path.exists():
        return {}
    frame = pd.read_csv(path, dtype={"tmdbId": "Int64", "imdbId": "Int64"})
    result: dict[int, str] = {}
    for row in frame.itertuples(index=False):
        if pd.isna(row.tmdbId) or pd.isna(row.imdbId):
            continue
        result[int(row.tmdbId)] = f"tt{int(row.imdbId):07d}"
    return result


def build_records() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    movies_path = RAW_DIR / "tmdb_5000_movies.csv"
    credits_path = RAW_DIR / "tmdb_5000_credits.csv"
    for path in (movies_path, credits_path):
        if not path.exists():
            raise SystemExit(f"Missing {path}. Run pipelines/download_data.py first.")

    movies = pd.read_csv(movies_path)
    credits = pd.read_csv(credits_path)
    credits = credits.drop_duplicates("movie_id", keep="first")
    merged = movies.merge(
        credits[["movie_id", "cast", "crew"]],
        left_on="id",
        right_on="movie_id",
        how="left",
        validate="one_to_one",
    )

    posters, poster_ids, poster_source = poster_lookup()
    imdb_ids = imdb_lookup()

    stats: dict[str, Any] = {
        "raw_movies": int(len(movies)),
        "raw_credits": int(len(credits)),
        "poster_ids_in_source": poster_ids,
        "poster_source": poster_source,
        "poster_ids_matched": 0,
        "dropped_not_released": 0,
        "dropped_no_title": 0,
        "dropped_no_genre": 0,
        "dropped_no_features": 0,
        "dropped_duplicate_id": 0,
        "missing_year": 0,
        "missing_runtime": 0,
        "missing_overview": 0,
        "missing_director": 0,
        "missing_cast": 0,
        "missing_keywords": 0,
        "missing_poster": 0,
    }

    records: list[dict[str, Any]] = []
    seen_ids: set[int] = set()

    for row in merged.to_dict("records"):
        tmdb_id = to_int(row.get("id"))
        title = clean_text(row.get("title")) or clean_text(row.get("original_title"))
        if not tmdb_id or not title:
            stats["dropped_no_title"] += 1
            continue
        if str(row.get("status") or "").strip() != "Released":
            stats["dropped_not_released"] += 1
            continue

        genres = names(row.get("genres"))
        keywords = names(row.get("keywords"))
        cast = names(row.get("cast"))[:5]
        director_list = directors(row.get("crew"))
        director = " / ".join(director_list) if director_list else None
        overview = clean_text(row.get("overview"))
        tagline = clean_text(row.get("tagline"))
        countries = names(row.get("production_countries"))

        if not genres:
            stats["dropped_no_genre"] += 1
            continue
        if not (genres or keywords or cast or director or overview):
            stats["dropped_no_features"] += 1
            continue
        if tmdb_id in seen_ids:
            stats["dropped_duplicate_id"] += 1
            continue

        year = parse_year(row.get("release_date"))
        runtime = to_int(row.get("runtime"))
        if runtime == 0:
            runtime = None
        vote_count = to_int(row.get("vote_count")) or 0
        vote_average = to_float(row.get("vote_average"))
        if vote_count == 0:
            vote_average = None
        poster = posters.get(tmdb_id)
        if poster:
            stats["poster_ids_matched"] += 1

        record = {
            "tmdb_id": tmdb_id,
            "imdb_id": imdb_ids.get(tmdb_id),
            "title": title,
            "original_title": clean_text(row.get("original_title")),
            "title_sort": title_sort_key(title),
            "year": year,
            "release_date": parse_date(row.get("release_date")),
            "runtime": runtime,
            "overview": overview,
            "tagline": tagline,
            "poster_path": poster,
            "vote_average": round(vote_average, 2) if vote_average is not None else None,
            "vote_count": vote_count,
            "popularity": round(to_float(row.get("popularity")) or 0.0, 4),
            "original_language": clean_text(row.get("original_language")),
            "director": director,
            "cast": cast,
            "genres": genres,
            "keywords": keywords,
            "countries": countries,
        }
        records.append(record)
        seen_ids.add(tmdb_id)

        stats["missing_year"] += int(year is None)
        stats["missing_runtime"] += int(runtime is None)
        stats["missing_overview"] += int(overview is None)
        stats["missing_director"] += int(director is None)
        stats["missing_cast"] += int(not cast)
        stats["missing_keywords"] += int(not keywords)
        stats["missing_poster"] += int(poster is None)

    records.sort(key=lambda item: item["tmdb_id"])
    stats["kept"] = len(records)
    stats["poster_coverage"] = round(1 - stats["missing_poster"] / len(records), 4) if records else 0.0

    genre_counter = Counter(genre for record in records for genre in record["genres"])
    language_counter = Counter(record["original_language"] or "tidak diketahui" for record in records)
    decade_counter = Counter((record["year"] // 10) * 10 for record in records if record["year"])
    title_counter = Counter((record["title"].lower(), record["year"]) for record in records)
    duplicate_titles = [key for key, count in title_counter.items() if count > 1]
    overview_lengths = [len(record["overview"].split()) for record in records if record["overview"]]
    runtime_values = [record["runtime"] for record in records if record["runtime"]]

    stats.update(
        {
            "genres": len(genre_counter),
            "genre_counts": dict(genre_counter.most_common()),
            "languages": len(language_counter),
            "language_counts": dict(language_counter.most_common(15)),
            "decades": {str(key): value for key, value in sorted(decade_counter.items())},
            "year_min": min((record["year"] for record in records if record["year"]), default=None),
            "year_max": max((record["year"] for record in records if record["year"]), default=None),
            "runtime_median": int(pd.Series(runtime_values).median()) if runtime_values else 0,
            "overview_words_median": int(pd.Series(overview_lengths).median()) if overview_lengths else 0,
            "duplicate_title_year_groups": len(duplicate_titles),
            "duplicate_title_year_examples": [
                {"title": title, "year": year} for title, year in sorted(duplicate_titles)[:8]
            ],
            "cast_coverage": round(1 - stats["missing_cast"] / len(records), 4),
            "director_coverage": round(1 - stats["missing_director"] / len(records), 4),
            "keyword_coverage": round(1 - stats["missing_keywords"] / len(records), 4),
            "overview_coverage": round(1 - stats["missing_overview"] / len(records), 4),
            "source_sha256": {
                "tmdb_5000_movies.csv": file_hash(RAW_DIR / "tmdb_5000_movies.csv"),
                "tmdb_5000_credits.csv": file_hash(RAW_DIR / "tmdb_5000_credits.csv"),
                "movies_metadata.csv": file_hash(RAW_DIR / "movies_metadata.csv"),
                "ml-latest-small.zip": file_hash(RAW_DIR / "ml-latest-small.zip"),
                **(
                    {"poster_paths.csv": file_hash(RAW_DIR / "poster_paths.csv")}
                    if (RAW_DIR / "poster_paths.csv").exists()
                    else {}
                ),
            },
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    )
    return records, stats


def write_clean_csv(records: list[dict[str, Any]]) -> tuple[Path, str]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(records)
    for column in ("cast", "genres", "keywords", "countries"):
        frame[column] = frame[column].map(lambda value: json.dumps(value, ensure_ascii=False))
    target = PROCESSED_DIR / "movies_clean.csv"
    frame.to_csv(target, index=False, encoding="utf-8")
    return target, file_hash(target)


def build_database(records: list[dict[str, Any]], stats: dict[str, Any], clean_hash: str) -> Path:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    target = PROCESSED_DIR / "reelmatch.db"
    target.unlink(missing_ok=True)
    connection = sqlite3.connect(target)
    connection.executescript(SCHEMA)
    connection.execute("PRAGMA synchronous = OFF")

    movie_rows = []
    genre_rows = []
    keyword_rows = []
    fts_rows = []
    for record in records:
        movie_rows.append(
            (
                record["tmdb_id"],
                record["imdb_id"],
                record["title"],
                record["original_title"],
                record["title_sort"],
                record["year"],
                record["release_date"],
                record["runtime"],
                record["overview"],
                record["tagline"],
                record["poster_path"],
                record["vote_average"],
                record["vote_count"],
                record["popularity"],
                record["original_language"],
                record["director"],
                json.dumps(record["cast"], ensure_ascii=False),
                json.dumps(record["genres"], ensure_ascii=False),
                json.dumps(record["keywords"], ensure_ascii=False),
                json.dumps(record["countries"], ensure_ascii=False),
                None,
            )
        )
        genre_rows.extend((record["tmdb_id"], genre) for genre in record["genres"])
        keyword_rows.extend((record["tmdb_id"], keyword) for keyword in record["keywords"])
        fts_rows.append(
            (
                record["tmdb_id"],
                record["title"],
                record["original_title"] or "",
                record["overview"] or "",
                record["director"] or "",
                " ".join(record["cast"]),
            )
        )

    connection.executemany(
        """
        INSERT INTO movies (
            tmdb_id, imdb_id, title, original_title, title_sort, year, release_date,
            runtime, overview, tagline, poster_path, vote_average, vote_count,
            popularity, original_language, director, cast_json, genres_json,
            keywords_json, countries_json, model_row
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        movie_rows,
    )
    connection.executemany(
        "INSERT INTO movie_genres (tmdb_id, genre) VALUES (?, ?)", genre_rows
    )
    connection.executemany(
        "INSERT INTO movie_keywords (tmdb_id, keyword) VALUES (?, ?)", keyword_rows
    )
    connection.executemany(
        """
        INSERT INTO movies_fts (rowid, title, original_title, overview, director, cast_text)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        fts_rows,
    )

    meta = {
        "dataset_version": "1.0",
        "built_at": stats["built_at"],
        "movie_count": str(len(records)),
        "genre_count": str(stats["genres"]),
        "clean_csv_sha256": clean_hash,
        "poster_coverage": str(stats["poster_coverage"]),
        "year_min": str(stats["year_min"]),
        "year_max": str(stats["year_max"]),
    }
    connection.executemany(
        "INSERT INTO meta (key, value) VALUES (?, ?)", list(meta.items())
    )
    connection.commit()
    connection.execute("ANALYZE")
    connection.commit()
    connection.close()
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()

    records, stats = build_records()
    clean_path, clean_hash = write_clean_csv(records)
    database = build_database(records, stats, clean_hash)
    stats["clean_csv"] = str(clean_path.relative_to(ROOT))
    stats["clean_csv_sha256"] = clean_hash
    stats["database"] = str(database.relative_to(ROOT))
    stats["database_bytes"] = database.stat().st_size

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS_DIR / "dataset_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"kept             {stats['kept']:,} films")
    print(f"dropped          {stats['dropped_not_released']} not released, "
          f"{stats['dropped_no_genre']} no genre, {stats['dropped_no_features']} no features")
    print(f"poster coverage  {stats['poster_coverage']:.1%}")
    print(f"years            {stats['year_min']} - {stats['year_max']}")
    print(f"database         {database} ({stats['database_bytes']:,} bytes)")
    print(f"stats            {ARTIFACTS_DIR / 'dataset_stats.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
