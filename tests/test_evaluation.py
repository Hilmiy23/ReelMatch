from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipelines.evaluate import (
    WEIGHT_VARIANTS,
    jaccard,
    recommend_with_weights,
    select_sample,
)


def test_jaccard_edge_cases():
    assert jaccard([], []) == 0.0
    assert jaccard(["Drama"], []) == 0.0
    assert jaccard(["Drama"], ["Drama"]) == 1.0
    assert jaccard(["Drama", "Romance"], ["Drama", "Action"]) == pytest.approx(1 / 3)
    assert jaccard(["Drama"], ["drama"]) == 0.0


def test_weight_variants_start_with_app_weights():
    name, weights = WEIGHT_VARIANTS[0]
    assert name == "Bobot aplikasi"
    assert weights == {
        "genres": 2.0,
        "keywords": 2.0,
        "cast": 1.5,
        "director": 1.0,
        "overview": 1.0,
    }
    assert sum(weights.values()) == 7.5


def test_recommend_with_weights_matches_model(recommender, movies):
    ids = recommend_with_weights(recommender, 76, recommender.weights, limit=5)
    assert len(ids) == 5
    assert 76 not in ids
    assert ids[0] == 80
    for tmdb_id in ids:
        assert movies[tmdb_id]["vote_count"] >= 25


def test_recommend_with_weights_handles_zero_weight_field(recommender):
    weights = {"genres": 2.0, "keywords": 2.0, "cast": 0.0, "director": 1.5, "overview": 1.0}
    ids = recommend_with_weights(recommender, 76, weights, limit=3)
    assert len(ids) == 3
    assert 76 not in ids


def test_select_sample_is_deterministic(recommender, movies):
    import random

    first = select_sample(recommender, movies, 10, random.Random(42))
    second = select_sample(recommender, movies, 10, random.Random(42))
    assert first == second
    assert len(first) == 10


def test_evaluation_artifact_is_valid(app):
    path = Path(app.config["ARTIFACTS_DIR"]) / "evaluation.json"
    if not path.exists():
        pytest.skip("Run pipelines/evaluate.py to produce evaluation.json.")
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["seed"] == 42
    assert payload["config"]["top_k"] == 10
    intrinsic = payload["intrinsic"]
    for key in ("genre_coherence", "keyword_coherence", "diversity", "coverage"):
        assert 0.0 <= intrinsic[key] <= 1.0
    movielens = payload["movielens"]
    assert movielens["users"] > 0
    assert movielens["test_items"] > 0
    for key in ("precision_at_10", "recall_at_10", "hit_rate_at_10", "ndcg_at_10", "coverage"):
        assert 0.0 <= movielens[key] <= 1.0
    assert 0.0 <= movielens["baseline"]["precision_at_10"] <= 1.0
    assert len(movielens["weights"]) == len(WEIGHT_VARIANTS)
    for row in movielens["weights"]:
        assert 0.0 <= row["genre_coherence"] <= 1.0
        assert 0.0 <= row["diversity"] <= 1.0
