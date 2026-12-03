from __future__ import annotations

import pytest

from app import db


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


def test_get_movie_parses_json_fields(context):
    movie = db.get_movie(76)
    assert movie["title"] == "Before Sunrise"
    assert movie["year"] == 1995
    assert "Drama" in movie["genres"]
    assert movie["cast"][0] == "Ethan Hawke"
    assert movie["director"] == "Richard Linklater"
    assert movie["vote_count"] == 959


def test_get_movie_missing_returns_none(context):
    assert db.get_movie(999_999_999) is None


def test_get_movies_by_ids_keeps_requested_order(context):
    movies = db.get_movies_by_ids([80, 76])
    assert [movie["tmdb_id"] for movie in movies] == [80, 76]
    assert db.get_movies_by_ids([]) == []


def test_exact_search_reports_ambiguous_titles(context):
    result = db.search_movies("Batman")
    assert result["exact_total"] == 2
    assert {movie["year"] for movie in result["exact"]} == {1989, 1966}
    assert result["total"] >= 2
    assert all(movie["title"] == "Batman" for movie in result["exact"])


def test_exact_search_is_case_insensitive(context):
    result = db.search_movies("before sunrise")
    assert result["exact_total"] == 1
    assert result["exact"][0]["tmdb_id"] == 76


def test_prefix_search_finds_partial_title(context):
    result = db.search_movies("spirited")
    assert result["total"] >= 1
    titles = [movie["title"] for movie in result["items"]]
    assert "Spirited Away" in titles
    assert result["fallback"] is False


def test_search_by_director(context):
    result = db.search_movies("Linklater")
    assert result["total"] >= 3
    titles = [movie["title"] for movie in result["items"]] + [
        movie["title"] for movie in result["exact"]
    ]
    assert "Before Sunrise" in titles
    assert any(movie["director"] == "Richard Linklater" for movie in result["items"])


def test_midword_search_uses_like_fallback(context):
    result = db.search_movies("unrise")
    assert result["total"] >= 1
    assert result["fallback"] is True
    assert any(movie["tmdb_id"] == 76 for movie in result["items"])


def test_search_without_query_is_empty(context):
    result = db.search_movies("   ")
    assert result["total"] == 0
    assert result["items"] == []
    assert result["exact"] == []
    assert result["pages"] == 0


def test_search_with_unknown_query_is_empty(context):
    result = db.search_movies("zzzznotafilm")
    assert result["total"] == 0
    assert result["items"] == []
    assert result["fallback"] is False


def test_search_respects_genre_and_decade_filters(context):
    result = db.search_movies("the", genre="Animation", decade=2000, per_page=50)
    assert result["total"] > 0
    for movie in result["items"]:
        assert "Animation" in movie["genres"]
        assert movie["year"] is not None and 2000 <= movie["year"] <= 2009


def test_browse_paginates_without_overlap(context):
    first = db.browse_movies(sort="judul", page=1, per_page=5)
    second = db.browse_movies(sort="judul", page=2, per_page=5)
    assert first["total"] == second["total"]
    assert len(first["items"]) == 5
    ids_first = {movie["tmdb_id"] for movie in first["items"]}
    ids_second = {movie["tmdb_id"] for movie in second["items"]}
    assert ids_first.isdisjoint(ids_second)


def test_browse_filter_returns_only_matching_movies(context):
    result = db.browse_movies(genre="Animation", decade=2010, per_page=100)
    assert result["total"] > 0
    for movie in result["items"]:
        assert "Animation" in movie["genres"]
        assert 2010 <= movie["year"] <= 2019


def test_browse_unknown_filter_is_empty(context):
    result = db.browse_movies(genre="Genre Yang Tidak Ada")
    assert result["total"] == 0
    assert result["pages"] == 1
    assert result["items"] == []


def test_filter_options_are_sorted(context):
    options = db.get_filter_options()
    totals = [genre["total"] for genre in options["genres"]]
    assert totals == sorted(totals, reverse=True)
    decades = [item["value"] for item in options["decades"]]
    assert decades == sorted(decades, reverse=True)
    assert options["genres"][0]["name"] == "Drama"


def test_suggest_titles_returns_prefix_matches(context):
    suggestions = db.suggest_titles("bef", limit=5)
    assert suggestions
    assert any(item["title"] == "Before Sunrise" for item in suggestions)
    assert len(suggestions) <= 5
    assert db.suggest_titles("") == []


def test_featured_movie_has_poster(context):
    featured = db.get_featured(("Spirited Away",))
    assert featured is not None
    assert featured["title"] == "Spirited Away"
    assert featured["poster_path"]


def test_genre_rail_returns_quality_movies(context):
    rail = db.get_genre_rail("Animation", limit=6)
    assert len(rail) == 6
    for movie in rail:
        assert "Animation" in movie["genres"]
        assert movie["vote_count"] >= 100
        assert movie["poster_path"]


def test_unknown_genre_rail_is_empty(context):
    assert db.get_genre_rail("Animasi") == []


def test_popular_movies_exclude_requested_ids(context):
    popular = db.get_popular(limit=4, exclude=[76])
    assert len(popular) == 4
    assert 76 not in [movie["tmdb_id"] for movie in popular]
    assert all(movie["poster_path"] for movie in popular)


def test_dataset_meta_is_present(context):
    meta = db.get_dataset_meta()
    assert meta.get("movie_count") == "4767"
    assert meta.get("dataset_version") == "1.0"


def test_manual_poster_override_is_applied(context):
    movie = db.get_movie(333355)
    assert movie["poster_path"] == "/bRO0tGUY9MFgyDBfDTGyZK1iDQL.jpg"


def test_poster_paths_are_local_and_safe(context, app):
    import sqlite3

    connection = sqlite3.connect(app.config["DATABASE"])
    try:
        paths = [
            row[0]
            for row in connection.execute(
                "SELECT poster_path FROM movies WHERE poster_path IS NOT NULL"
            )
        ]
    finally:
        connection.close()
    assert len(paths) == 4742
    assert all(path.startswith("/") and ".." not in path for path in paths)
    meta = db.get_dataset_meta()
    assert float(meta["poster_coverage"]) >= 0.99
