from __future__ import annotations

import json

import numpy as np
import pytest

from app.services.features import (
    DEFAULT_WEIGHTS,
    FIELDS,
    WEIGHT_TOTAL,
    FeatureSpace,
    as_list,
    movie_document,
    normalize_term,
    shared_display,
)


def test_default_weights_and_total():
    assert DEFAULT_WEIGHTS == {
        "genres": 2.0,
        "keywords": 2.0,
        "cast": 1.5,
        "director": 1.0,
        "overview": 1.0,
    }
    assert WEIGHT_TOTAL == 7.5
    assert [field.name for field in FIELDS] == list(DEFAULT_WEIGHTS)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Science Fiction", "science_fiction"),
        ("  Film-Noir  ", "film_noir"),
        ("Amélie", "amelie"),
        ("", ""),
        (None, ""),
    ],
)
def test_normalize_term(raw, expected):
    assert normalize_term(raw) == expected


def test_as_list_accepts_json_and_dicts():
    payload = json.dumps([{"name": "Drama"}, {"name": "Romance"}])
    assert as_list(payload) == ["Drama", "Romance"]
    assert as_list([{"name": "Drama"}, "Comedy", None]) == ["Drama", "Comedy"]
    assert as_list(None) == []
    assert as_list("Drama") == ["Drama"]


def test_movie_document_limits_cast_to_three():
    movie = {
        "cast": ["A", "B", "C", "D"],
        "genres": ["Science Fiction"],
        "keywords": ["Time Travel"],
        "director": "Someone",
        "overview": "A plot.",
    }
    assert movie_document(movie, "cast").split() == ["a", "b", "c"]
    assert movie_document(movie, "genres") == "science_fiction"
    assert movie_document(movie, "keywords") == "time_travel"
    assert movie_document(movie, "director") == "someone"
    assert movie_document(movie, "overview") == "A plot."


def test_movie_document_rejects_unknown_field():
    with pytest.raises(KeyError):
        movie_document({}, "poster")


def test_feature_space_normalizes_each_block():
    movies = [
        {
            "genres": ["Drama", "Romance"],
            "keywords": ["dialogue", "walking"],
            "cast": ["A", "B"],
            "director": "D",
            "overview": "Two people walk and talk in a city.",
        },
        {
            "genres": ["Action"],
            "keywords": ["explosion"],
            "cast": ["C"],
            "director": "E",
            "overview": "A city explodes while a car chases a train.",
        },
        {
            "genres": ["Drama"],
            "keywords": [],
            "cast": [],
            "director": "D",
            "overview": "A quiet room and a long letter.",
        },
    ]
    space = FeatureSpace().fit(movies)
    assert set(space.blocks) == set(DEFAULT_WEIGHTS)
    for block in space.blocks.values():
        assert block.shape[0] == 3
        norms = np.sqrt(block.multiply(block).sum(axis=1)).A.ravel()
        assert np.allclose(norms[norms > 0], 1.0, atol=1e-5)
    assert space.total_weight() == 7.5
    assert space.top_terms("genres")


def test_feature_space_save_and_load(tmp_path):
    movies = [
        {
            "genres": ["Drama"],
            "keywords": ["dialogue"],
            "cast": ["A"],
            "director": "D",
            "overview": "Two people talk.",
        },
        {
            "genres": ["Action"],
            "keywords": ["explosion"],
            "cast": ["B"],
            "director": "E",
            "overview": "A car explodes.",
        },
    ]
    space = FeatureSpace().fit(movies)
    space.save(tmp_path)
    loaded = FeatureSpace.load(tmp_path)
    assert loaded.weights == space.weights
    for field in DEFAULT_WEIGHTS:
        assert loaded.blocks[field].shape == space.blocks[field].shape
        assert np.allclose(
            loaded.blocks[field].toarray(), space.blocks[field].toarray(), atol=1e-6
        )


def test_shared_display_preserves_order_and_limit():
    left = ["Science Fiction", "Drama", "Time Travel"]
    right = ["drama", "time travel"]
    assert shared_display(left, right) == ["Drama", "Time Travel"]
    assert shared_display(left, right, 1) == ["Drama"]
    assert shared_display(["Drama"], ["Action"]) == []
