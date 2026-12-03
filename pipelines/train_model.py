"""Fit the weighted TF-IDF model and save the artifacts used by the web app.

Run from the project root:
    .venv\\Scripts\\python.exe pipelines/train_model.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.features import DEFAULT_WEIGHTS, FIELDS, FeatureSpace, as_list  # noqa: E402
from app.services.recommender import Recommender  # noqa: E402

PROCESSED_DIR = ROOT / "data" / "processed"
ARTIFACTS_DIR = ROOT / "artifacts"


def load_records(path: Path) -> list[dict[str, Any]]:
    frame = pd.read_csv(path)
    records: list[dict[str, Any]] = []
    for row in frame.to_dict("records"):
        record = dict(row)
        for column in ("cast", "genres", "keywords", "countries"):
            record[column] = as_list(record.get(column))
        record["tmdb_id"] = int(record["tmdb_id"])
        records.append(record)
    records.sort(key=lambda item: item["tmdb_id"])
    return records


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_examples(
    records: list[dict[str, Any]],
    space: FeatureSpace,
    movie_ids: list[int],
    meta: dict[str, Any],
    titles: tuple[str, ...],
    n: int = 5,
) -> dict[str, Any]:
    movies = {int(record["tmdb_id"]): record for record in records}
    recommender = Recommender(
        space.blocks, movie_ids, meta, movies, min_vote_count=0, min_score=0.0
    )
    examples: dict[str, Any] = {}
    for title in titles:
        match = next(
            (
                record
                for record in records
                if str(record["title"]).casefold() == title.casefold()
            ),
            None,
        )
        if match is None:
            continue
        results = recommender.recommend(int(match["tmdb_id"]), limit=n)
        examples[title] = [
            {
                "tmdb_id": int(item["tmdb_id"]),
                "title": item["title"],
                "year": item.get("year"),
                "score": item["score"],
                "reasons": item["reasons"],
            }
            for item in results
        ]
    return examples


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean-csv", default=str(PROCESSED_DIR / "movies_clean.csv"))
    parser.add_argument("--model-dir", default=str(PROCESSED_DIR / "model"))
    parser.add_argument("--db", default=str(PROCESSED_DIR / "reelmatch.db"))
    parser.add_argument(
        "--weights",
        default=None,
        help='JSON overrides, for example {"genres": 3.0, "overview": 0.5}.',
    )
    args = parser.parse_args()

    clean_path = Path(args.clean_csv)
    if not clean_path.exists():
        raise SystemExit(f"Missing {clean_path}. Run pipelines/build_dataset.py first.")

    records = load_records(clean_path)
    weights = dict(DEFAULT_WEIGHTS)
    if args.weights:
        weights.update({key: float(value) for key, value in json.loads(args.weights).items()})

    started = time.perf_counter()
    space = FeatureSpace(weights=weights).fit(records)
    elapsed = time.perf_counter() - started

    model_dir = Path(args.model_dir)
    meta = space.save(model_dir)
    movie_ids = [int(record["tmdb_id"]) for record in records]
    (model_dir / "movie_ids.json").write_text(
        json.dumps(movie_ids, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    database = Path(args.db)
    if database.exists():
        connection = sqlite3.connect(database)
        connection.executemany(
            "UPDATE movies SET model_row = ? WHERE tmdb_id = ?",
            [(index, tmdb_id) for index, tmdb_id in enumerate(movie_ids)],
        )
        connection.commit()
        connection.close()

    model_hash = hashlib.sha256()
    for field in space.weights:
        model_hash.update((model_dir / f"block_{field}.npz").read_bytes())
    model_hash.update(json.dumps(movie_ids).encode("utf-8"))

    stats: dict[str, Any] = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "movie_count": len(records),
        "weights": {key: float(value) for key, value in space.weights.items()},
        "weight_total": space.total_weight(),
        "scoring": meta["scoring"],
        "fields": [
            {
                "name": field.name,
                "label": field.label,
                "weight": float(space.weights[field.name]),
                "description": field.description,
            }
            for field in FIELDS
        ],
        "blocks": meta["blocks"],
        "train_seconds": round(elapsed, 3),
        "model_dir": str(model_dir.relative_to(ROOT)),
        "model_hash": model_hash.hexdigest(),
        "clean_csv_sha256": sha256(clean_path),
        "artifact_bytes": {
            name: (model_dir / name).stat().st_size
            for name in sorted(path.name for path in model_dir.iterdir())
        },
        "top_terms": {field.name: space.top_terms(field.name, 10) for field in FIELDS},
        "examples": build_examples(
            records,
            space,
            movie_ids,
            meta,
            ("Before Sunrise", "The Godfather", "Spirited Away", "Mad Max: Fury Road"),
        ),
    }
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    (ARTIFACTS_DIR / "model_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"films            {len(records):,}")
    total_nnz = sum(block.nnz for block in space.blocks.values())
    print(f"blocks           {len(space.blocks)} fields, {total_nnz:,} non-zero values")
    print(f"train time       {elapsed:.2f}s")
    print(f"weights          {space.weights}")
    print(f"model            {model_dir}")
    for title, example in stats["examples"].items():
        if example:
            names = ", ".join(f"{item['title']} ({item['score']:.3f})" for item in example[:3])
            print(f"example          {title} -> {names}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
