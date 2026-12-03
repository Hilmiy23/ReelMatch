"""Offline evaluation for ReelMatch.

Two evaluations are produced:

1. Intrinsic quality of the recommendation lists over a random sample of the
   catalog: genre coherence, keyword coherence, intra-list diversity, and
   catalog coverage.
2. MovieLens Latest Small as an external relevance signal. Ratings are mapped
   to the catalog through TMDb IDs from ``links.csv``. For every user, liked
   films (rating >= 4) are split 80/20; the 80% builds a per-field profile and
   the 20% is held out for testing. Already rated films never enter the
   candidate set.

The popularity baseline ranks the same candidate set by TMDb vote count. All
numbers come from this script; nothing is hard-coded into the templates.

Usage:
    .venv/Scripts/python.exe pipelines/evaluate.py
    .venv/Scripts/python.exe pipelines/evaluate.py --users 200 --sample 120
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import ARTIFACTS_DIR, PROCESSED_DIR  # noqa: E402
from app.db import MOVIE_COLUMNS, parse_movie  # noqa: E402
from app.services.recommender import Recommender  # noqa: E402

SEED = 42
TOP_K = 10
MIN_VOTE_COUNT = 25
MIN_SCORE = 0.05

WEIGHT_VARIANTS: tuple[tuple[str, dict[str, float]], ...] = (
    ("Bobot aplikasi", {"genres": 2.0, "keywords": 2.0, "cast": 1.5, "director": 1.0, "overview": 1.0}),
    ("Genre dominan", {"genres": 6.0, "keywords": 1.0, "cast": 0.5, "director": 0.5, "overview": 0.5}),
    ("Tanpa pemain", {"genres": 2.0, "keywords": 2.0, "cast": 0.0, "director": 1.5, "overview": 1.0}),
    ("Bobot setara", {"genres": 1.0, "keywords": 1.0, "cast": 1.0, "director": 1.0, "overview": 1.0}),
)


def load_movies(database: Path) -> dict[int, dict[str, Any]]:
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(f"SELECT {MOVIE_COLUMNS} FROM movies").fetchall()
    finally:
        connection.close()
    return {int(row["tmdb_id"]): parse_movie(row) for row in rows}


def load_movielens(raw_dir: Path, catalog: set[int]) -> tuple[dict[int, dict[int, float]], dict[int, int]]:
    """Return ratings per user and the MovieLens -> TMDb map, restricted to the catalog."""
    links: dict[int, int] = {}
    with (raw_dir / "ml-latest-small" / "links.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            raw = (row.get("tmdbId") or "").strip()
            if not raw:
                continue
            try:
                tmdb_id = int(float(raw))
            except ValueError:
                continue
            if tmdb_id in catalog:
                links[int(row["movieId"])] = tmdb_id

    ratings: dict[int, dict[int, float]] = {}
    with (raw_dir / "ml-latest-small" / "ratings.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            movie_id = int(row["movieId"])
            tmdb_id = links.get(movie_id)
            if tmdb_id is None:
                continue
            ratings.setdefault(int(row["userId"]), {})[tmdb_id] = float(row["rating"])
    return ratings, links


def jaccard(left: list[str], right: list[str]) -> float:
    a, b = set(left), set(right)
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def pair_scores(recommender: Recommender, rows: list[int], weights: dict[str, float]) -> np.ndarray:
    """Weighted per-field cosine for every pair of model rows."""
    total_weight = sum(weights.values()) or 1.0
    combined = np.zeros((len(rows), len(rows)), dtype=np.float32)
    for field, block in recommender.blocks.items():
        weight = float(weights.get(field, 0.0))
        if weight <= 0:
            continue
        sub = block[rows]
        combined += weight * (sub @ sub.T).toarray().astype(np.float32)
    return combined / total_weight


def select_sample(
    recommender: Recommender,
    movies: dict[int, dict[str, Any]],
    sample_size: int,
    rng: random.Random,
) -> list[int]:
    eligible = [
        tmdb_id
        for tmdb_id, movie in movies.items()
        if tmdb_id in recommender.id_to_row
        and int(movie.get("vote_count") or 0) >= MIN_VOTE_COUNT
    ]
    eligible.sort()
    return rng.sample(eligible, min(sample_size, len(eligible)))


def recommend_with_weights(
    recommender: Recommender,
    tmdb_id: int,
    weights: dict[str, float],
    limit: int = TOP_K,
) -> list[int]:
    """Rank the catalog for one film with a given weight configuration."""
    row = recommender.id_to_row.get(int(tmdb_id))
    if row is None:
        return []
    total_weight = sum(weights.values()) or 1.0
    scores = np.zeros(len(recommender.movie_ids), dtype=np.float32)
    for field, block in recommender.blocks.items():
        weight = float(weights.get(field, 0.0))
        if weight <= 0:
            continue
        scores += weight * (block.getrow(row) @ block.T).toarray().ravel()
    scores /= total_weight

    order = np.lexsort((-recommender.vote_counts, -scores))
    results: list[int] = []
    for candidate in order:
        candidate = int(candidate)
        if candidate == row:
            continue
        if float(scores[candidate]) < MIN_SCORE:
            break
        candidate_id = recommender.movie_ids[candidate]
        if int(recommender.movies[candidate_id].get("vote_count") or 0) < MIN_VOTE_COUNT:
            continue
        results.append(candidate_id)
        if len(results) >= limit:
            break
    return results


def intrinsic_metrics(
    recommender: Recommender,
    movies: dict[int, dict[str, Any]],
    sample: list[int],
    weights: dict[str, float],
) -> dict[str, Any]:
    genre_scores: list[float] = []
    keyword_scores: list[float] = []
    diversities: list[float] = []
    recommended_ids: set[int] = set()
    list_sizes: list[int] = []
    empty_lists = 0

    for tmdb_id in sample:
        ids = recommend_with_weights(recommender, tmdb_id, weights)
        if not ids:
            empty_lists += 1
            continue
        recommended_ids.update(ids)
        list_sizes.append(len(ids))

        query = movies[tmdb_id]
        genre_scores.extend(
            jaccard(query.get("genres") or [], movies[item_id].get("genres") or []) for item_id in ids
        )
        keyword_scores.extend(
            jaccard(query.get("keywords") or [], movies[item_id].get("keywords") or [])
            for item_id in ids
        )
        if len(ids) > 1:
            rows = [recommender.id_to_row[item_id] for item_id in ids]
            matrix = pair_scores(recommender, rows, weights)
            upper = matrix[np.triu_indices(len(rows), k=1)]
            diversities.append(float(1.0 - upper.mean()))

    pool = sum(
        1
        for tmdb_id in movies
        if tmdb_id in recommender.id_to_row
        and int(movies[tmdb_id].get("vote_count") or 0) >= MIN_VOTE_COUNT
    )
    return {
        "sample": len(sample),
        "queries_with_results": len(list_sizes),
        "empty_lists": empty_lists,
        "average_list_length": round(float(np.mean(list_sizes)), 3) if list_sizes else 0.0,
        "genre_coherence": round(float(np.mean(genre_scores)), 4) if genre_scores else 0.0,
        "keyword_coherence": round(float(np.mean(keyword_scores)), 4) if keyword_scores else 0.0,
        "diversity": round(float(np.mean(diversities)), 4) if diversities else 0.0,
        "coverage": round(len(recommended_ids) / pool, 4) if pool else 0.0,
        "catalog_pool": pool,
        "distinct_recommended": len(recommended_ids),
        "metric_notes": {
            "genre_coherence": "Rata-rata Jaccard genre antara film kueri dan setiap rekomendasi.",
            "keyword_coherence": "Rata-rata Jaccard kata kunci antara film kueri dan setiap rekomendasi.",
            "diversity": "Satu dikurangi rata-rata cosine berbobot antar rekomendasi dalam satu daftar.",
            "coverage": "Bagian katalog (minimal 25 suara) yang muncul di sedikitnya satu daftar sampel.",
        },
    }


def build_profiles(
    recommender: Recommender,
    ratings: dict[int, dict[int, float]],
    rng: random.Random,
    user_limit: int | None,
) -> tuple[list[dict[str, Any]], int]:
    """Split liked films per user and build per-field mean vectors."""
    users = sorted(ratings)
    rng.shuffle(users)
    if user_limit is not None:
        users = users[:user_limit]

    profiles: list[dict[str, Any]] = []
    test_items = 0
    for user_id in users:
        user_ratings = ratings[user_id]
        liked = [
            tmdb_id
            for tmdb_id, rating in user_ratings.items()
            if rating >= 4.0 and tmdb_id in recommender.id_to_row
        ]
        if len(liked) < 3:
            continue
        liked.sort()
        rng.shuffle(liked)
        holdout = max(1, round(len(liked) * 0.2))
        test = liked[:holdout]
        profile_ids = liked[holdout:]
        if not test or not profile_ids:
            continue

        vectors: dict[str, np.ndarray] = {}
        for field, block in recommender.blocks.items():
            rows = [recommender.id_to_row[tmdb_id] for tmdb_id in profile_ids]
            mean = np.asarray(block[rows].mean(axis=0)).ravel().astype(np.float32)
            norm = float(np.linalg.norm(mean))
            vectors[field] = mean / norm if norm else mean

        seen_rows = np.array(
            [
                recommender.id_to_row[tmdb_id]
                for tmdb_id in user_ratings
                if tmdb_id in recommender.id_to_row and tmdb_id not in test
            ],
            dtype=np.int64,
        )
        profiles.append(
            {
                "user": user_id,
                "vectors": vectors,
                "test": test,
                "seen_rows": seen_rows,
            }
        )
        test_items += len(test)
    return profiles, test_items


def rank_with_weights(
    recommender: Recommender,
    profiles: list[dict[str, Any]],
    weights: dict[str, float],
    candidate_mask: np.ndarray,
    vote_counts: np.ndarray,
) -> dict[str, Any]:
    total_weight = sum(weights.values()) or 1.0
    precision: list[float] = []
    recall: list[float] = []
    hits: list[float] = []
    ndcg: list[float] = []
    covered: set[int] = set()

    for profile in profiles:
        scores = np.zeros(len(recommender.movie_ids), dtype=np.float32)
        for field, block in recommender.blocks.items():
            weight = float(weights.get(field, 0.0))
            vector = profile["vectors"].get(field)
            if weight <= 0 or vector is None or not np.any(vector):
                continue
            scores += weight * (block @ vector)
        scores /= total_weight
        scores[~candidate_mask] = -np.inf
        scores[profile["seen_rows"]] = -np.inf

        top = np.lexsort((-vote_counts, -scores))[:TOP_K]
        top_ids = [recommender.movie_ids[int(row)] for row in top if np.isfinite(scores[int(row)])]
        relevant = set(profile["test"])
        found = relevant.intersection(top_ids)

        precision.append(len(found) / TOP_K)
        recall.append(len(found) / len(relevant))
        hits.append(1.0 if found else 0.0)
        dcg = sum(1.0 / np.log2(index + 2) for index, tmdb_id in enumerate(top_ids) if tmdb_id in relevant)
        ideal = sum(1.0 / np.log2(index + 2) for index in range(min(len(relevant), TOP_K)))
        ndcg.append(dcg / ideal if ideal else 0.0)
        covered.update(top_ids)

    pool = int(candidate_mask.sum())
    return {
        "precision_at_10": round(float(np.mean(precision)), 4) if precision else 0.0,
        "recall_at_10": round(float(np.mean(recall)), 4) if recall else 0.0,
        "hit_rate_at_10": round(float(np.mean(hits)), 4) if hits else 0.0,
        "ndcg_at_10": round(float(np.mean(ndcg)), 4) if ndcg else 0.0,
        "coverage": round(len(covered) / pool, 4) if pool else 0.0,
        "catalog_pool": pool,
        "distinct_recommended": len(covered),
    }


def popularity_baseline(
    recommender: Recommender,
    profiles: list[dict[str, Any]],
    candidate_mask: np.ndarray,
    vote_counts: np.ndarray,
) -> dict[str, Any]:
    order = np.lexsort((-vote_counts, -candidate_mask.astype(np.int8)))
    popularity = [int(row) for row in order if candidate_mask[int(row)]]

    precision: list[float] = []
    recall: list[float] = []
    hits: list[float] = []
    ndcg: list[float] = []
    covered: set[int] = set()

    for profile in profiles:
        rated = set(int(row) for row in profile["seen_rows"])
        top_ids: list[int] = []
        for row in popularity:
            if row in rated:
                continue
            top_ids.append(recommender.movie_ids[row])
            if len(top_ids) >= TOP_K:
                break
        relevant = set(profile["test"])
        found = relevant.intersection(top_ids)
        precision.append(len(found) / TOP_K)
        recall.append(len(found) / len(relevant))
        hits.append(1.0 if found else 0.0)
        dcg = sum(1.0 / np.log2(index + 2) for index, tmdb_id in enumerate(top_ids) if tmdb_id in relevant)
        ideal = sum(1.0 / np.log2(index + 2) for index in range(min(len(relevant), TOP_K)))
        ndcg.append(dcg / ideal if ideal else 0.0)
        covered.update(top_ids)

    pool = int(candidate_mask.sum())
    return {
        "precision_at_10": round(float(np.mean(precision)), 4) if precision else 0.0,
        "recall_at_10": round(float(np.mean(recall)), 4) if recall else 0.0,
        "hit_rate_at_10": round(float(np.mean(hits)), 4) if hits else 0.0,
        "ndcg_at_10": round(float(np.mean(ndcg)), 4) if ndcg else 0.0,
        "coverage": round(len(covered) / pool, 4) if pool else 0.0,
        "catalog_pool": pool,
        "distinct_recommended": len(covered),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ReelMatch offline.")
    parser.add_argument("--sample", type=int, default=200, help="Catalog films for intrinsic metrics.")
    parser.add_argument("--users", type=int, default=0, help="Limit MovieLens users (0 = all eligible).")
    parser.add_argument("--skip-weights", action="store_true", help="Skip weight-variant comparison.")
    args = parser.parse_args()

    started = time.perf_counter()
    rng = random.Random(SEED)
    database = PROCESSED_DIR / "reelmatch.db"
    raw_dir = Path(__file__).resolve().parents[1] / "data" / "raw"

    if not database.exists():
        raise SystemExit(f"Database not found: {database}. Run pipelines/build_dataset.py first.")

    movies = load_movies(database)
    recommender = Recommender.load(
        PROCESSED_DIR / "model",
        movies,
        min_vote_count=MIN_VOTE_COUNT,
        min_score=MIN_SCORE,
    )

    print(f"Catalog: {len(movies)} films, model rows: {len(recommender.movie_ids)}")
    sample = select_sample(recommender, movies, args.sample, rng)
    intrinsic = intrinsic_metrics(recommender, movies, sample, recommender.weights)
    print(
        "Intrinsic:",
        f"genre={intrinsic['genre_coherence']}",
        f"keywords={intrinsic['keyword_coherence']}",
        f"diversity={intrinsic['diversity']}",
        f"coverage={intrinsic['coverage']}",
    )

    ratings, links = load_movielens(raw_dir, set(movies))
    profiles, test_items = build_profiles(
        recommender, ratings, rng, args.users or None
    )
    print(f"MovieLens: {len(profiles)} users, {test_items} held-out liked films, {len(links)} mapped movies")

    candidate_mask = np.array(
        [
            int(movies[tmdb_id].get("vote_count") or 0) >= MIN_VOTE_COUNT
            for tmdb_id in recommender.movie_ids
        ],
        dtype=bool,
    )
    vote_counts = recommender.vote_counts

    results: list[dict[str, Any]] = []
    for name, weights in WEIGHT_VARIANTS:
        if args.skip_weights and name != WEIGHT_VARIANTS[0][0]:
            continue
        metrics = rank_with_weights(recommender, profiles, weights, candidate_mask, vote_counts)
        quality = intrinsic_metrics(recommender, movies, sample, weights)
        results.append(
            {
                "name": name,
                "weights": weights,
                **metrics,
                "genre_coherence": quality["genre_coherence"],
                "keyword_coherence": quality["keyword_coherence"],
                "diversity": quality["diversity"],
            }
        )
        print(
            f"  {name}: P@10={metrics['precision_at_10']}",
            f"R@10={metrics['recall_at_10']}",
            f"nDCG@10={metrics['ndcg_at_10']}",
            f"coverage={metrics['coverage']}",
            f"genre={quality['genre_coherence']}",
            f"diversity={quality['diversity']}",
        )

    baseline = popularity_baseline(recommender, profiles, candidate_mask, vote_counts)
    main_metrics = results[0]
    movielens = {
        "users": len(profiles),
        "test_items": test_items,
        "catalog_movies": int(candidate_mask.sum()),
        "mapped_movies": len(links),
        "mapped_ratings": sum(len(values) for values in ratings.values()),
        "split": "80% liked films for the profile, 20% held out for testing",
        "precision_at_10": main_metrics["precision_at_10"],
        "recall_at_10": main_metrics["recall_at_10"],
        "hit_rate_at_10": main_metrics["hit_rate_at_10"],
        "ndcg_at_10": main_metrics["ndcg_at_10"],
        "coverage": main_metrics["coverage"],
        "baseline": baseline,
        "weights": results,
    }

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runtime_seconds": round(time.perf_counter() - started, 2),
        "seed": SEED,
        "config": {
            "top_k": TOP_K,
            "min_vote_count": MIN_VOTE_COUNT,
            "min_score": MIN_SCORE,
            "intrinsic_sample": intrinsic["sample"],
        },
        "intrinsic": intrinsic,
        "movielens": movielens,
    }

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    target = ARTIFACTS_DIR / "evaluation.json"
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {target} in {payload['runtime_seconds']}s")


if __name__ == "__main__":
    main()
