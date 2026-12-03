from __future__ import annotations

import numpy as np
import pytest


@pytest.fixture(scope="module")
def before_sunrise(recommender):
    return recommender.movies[76]


def test_model_weights_match_feature_space(recommender):
    assert recommender.weights == {
        "genres": 2.0,
        "keywords": 2.0,
        "cast": 1.5,
        "director": 1.0,
        "overview": 1.0,
    }
    assert recommender.total_weight == 7.5
    assert len(recommender.movie_ids) == 4767


def test_score_row_is_bounded_and_self_score_is_one(recommender):
    row = recommender.id_to_row[76]
    scores = recommender.score_row(row)
    assert scores.shape == (len(recommender.movie_ids),)
    assert float(scores.min()) >= 0.0
    assert float(scores.max()) <= 1.0 + 1e-6
    assert scores[row] == pytest.approx(1.0, abs=1e-5)


def test_scores_are_symmetric(recommender):
    left = recommender.id_to_row[76]
    right = recommender.id_to_row[80]
    assert recommender.score_row(left)[right] == pytest.approx(
        recommender.score_row(right)[left], abs=1e-6
    )


def test_recommend_returns_ranked_quality_results(recommender):
    results = recommender.recommend(76, limit=8)
    assert len(results) == 8
    assert 76 not in [item["tmdb_id"] for item in results]
    scores = [item["score"] for item in results]
    assert scores == sorted(scores, reverse=True)
    for item in results:
        assert item["vote_count"] >= 25
        assert item["score"] >= 0.05
        assert item["reasons"]
        assert item["title"]
        assert 0 <= item["score_pct"] <= 100
        contributions = sum(item["contributions"].values())
        assert contributions == pytest.approx(item["score"], abs=1e-3)


def test_before_sunrise_finds_the_sequels(recommender):
    results = recommender.recommend(76, limit=5)
    titles = [item["title"] for item in results]
    assert "Before Sunset" in titles
    assert "Before Midnight" in titles
    assert titles[0] == "Before Sunset"


def test_unknown_movie_returns_no_recommendations(recommender):
    assert recommender.recommend(999_999_999) == []
    assert recommender.recommend_ids(999_999_999) == []


def test_recommend_ids_respects_limit_and_threshold(recommender):
    items = recommender.recommend_ids(76, limit=3)
    assert len(items) == 3
    assert all(score >= recommender.min_score for _, score in items)
    assert all(isinstance(tmdb_id, int) for tmdb_id, _ in items)


def test_explain_reports_shared_fields(recommender):
    explanation = recommender.explain(76, 80)
    assert "Genre sama: Drama, Romance" in explanation["reasons"]
    assert explanation["shared"]["genres"] == ["Drama", "Romance"]
    assert set(explanation["field_cosine"]) == set(recommender.weights)
    for value in explanation["field_cosine"].values():
        assert 0.0 <= value <= 1.0 + 1e-6
    assert explanation["contributions"]["genres"] > 0


def test_explain_handles_unknown_movie(recommender):
    explanation = recommender.explain(76, 999_999_999)
    assert explanation["reasons"] == []
    assert explanation["contributions"] == {}


def test_pair_field_cosine_is_symmetric(recommender):
    left = recommender.id_to_row[76]
    right = recommender.id_to_row[129]
    forward = recommender.pair_field_cosine(left, right)
    backward = recommender.pair_field_cosine(right, left)
    for field in forward:
        assert forward[field] == pytest.approx(backward[field], abs=1e-6)


def test_model_info_shape(recommender):
    info = recommender.model_info()
    assert info["movie_count"] == 4767
    assert info["weight_total"] == 7.5
    assert set(info["blocks"]) == set(recommender.weights)
    for block in info["blocks"].values():
        assert block["shape"][0] == 4767
        assert block["nnz"] >= 0
