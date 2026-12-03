from __future__ import annotations

import re


def test_home_page(client):
    response = client.get("/")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "ReelMatch" in page
    assert "Satu judul" in page
    assert "Lihat film dan rekomendasinya" in page
    assert "Teratas di tiap genre" in page
    assert "Animation" in page
    assert "4.767" in page


def test_search_page_without_query_shows_start_state(client):
    page = client.get("/cari").get_data(as_text=True)
    assert "Masukkan satu judul." in page
    assert "Film dengan nilai tertinggi" in page


def test_search_page_flags_ambiguous_titles(client):
    response = client.get("/cari?q=Batman")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Ada 2 film dengan judul yang sama." in page
    assert "1989" in page and "1966" in page
    assert "Pilih lewat tahun rilis atau sutradara" in page


def test_search_page_shows_exact_match(client):
    page = client.get("/cari?q=Before+Sunrise").get_data(as_text=True)
    assert "Satu film cocok persis" in page
    assert "Before Sunset" in page


def test_search_page_explains_like_fallback(client):
    page = client.get("/cari?q=unrise").get_data(as_text=True)
    assert "cocok sebagian" in page
    assert "Before Sunrise" in page


def test_search_page_empty_state(client):
    page = client.get("/cari?q=zzzznotafilm").get_data(as_text=True)
    assert "Tidak ada film yang cocok" in page
    assert "Telusuri katalog tanpa kata kunci" in page


def test_search_page_clamps_invalid_page(client):
    response = client.get("/cari?q=the&halaman=abc")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "pagination__step is-disabled" in page
    assert "hasil" in page


def test_movie_detail_page(client):
    response = client.get("/film/76")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Before Sunrise" in page
    assert "Richard Linklater" in page
    assert "Film yang mirip" in page
    assert "Before Sunset" in page
    assert "Komposisi skor" in page
    assert "kemiripan" in page
    assert "score-meter" in page
    assert "Halaman TMDb" in page


def test_movie_detail_missing_poster_uses_fallback(client):
    page = client.get("/film/183894").get_data(as_text=True)
    assert 'aria-label="Poster Emma tidak tersedia"' in page
    assert "poster__fallback" in page


def test_movie_detail_404(client):
    response = client.get("/film/999999999")
    assert response.status_code == 404
    page = response.get_data(as_text=True)
    assert "Halaman ini tidak ada." in page


def test_browse_page_and_filters(client):
    response = client.get("/jelajah?genre=Animation&dekade=2000")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Semua film di katalog" in page
    assert "dalam genre Animation" in page
    assert "dari dekade 2000an" in page
    assert "Hapus filter" in page


def test_browse_empty_filter_state(client):
    page = client.get("/jelajah?genre=Tidak+Ada").get_data(as_text=True)
    assert "Tidak ada film dengan filter ini" in page
    assert "Hapus semua filter" in page


def test_about_page(client):
    response = client.get("/tentang")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "content-based filtering" in page
    assert "Presisi@10" in page
    assert "Bobot aplikasi" in page
    assert "7,5" in page
    assert "MovieLens" in page
    assert "This product uses the TMDb API" in page


def test_security_headers(client):
    response = client.get("/")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    policy = response.headers["Content-Security-Policy"]
    assert "script-src 'self'" in policy
    assert "img-src 'self' https://image.tmdb.org data:" in policy
    assert "frame-ancestors 'none'" in policy


def test_static_assets(client):
    css = client.get("/static/css/app.css")
    assert css.status_code == 200
    assert css.mimetype == "text/css"
    script = client.get("/static/js/app.js")
    assert script.status_code == 200
    assert "javascript" in script.mimetype
    font = client.get("/static/fonts/fraunces-normal-latin.woff2")
    assert font.status_code == 200


def test_api_search_requires_query(client):
    response = client.get("/api/cari")
    assert response.status_code == 400
    assert response.get_json()["error"]


def test_api_search_returns_movies(client):
    payload = client.get("/api/cari?q=Batman&limit=5").get_json()
    assert payload["count"] >= 2
    assert payload["results"]
    for item in payload["results"]:
        assert set(item) == {"tmdb_id", "title", "year", "director", "genres", "poster_path"}
    assert len(payload["results"]) <= 5


def test_api_search_clamps_limit(client):
    payload = client.get("/api/cari?q=the&limit=999").get_json()
    assert len(payload["results"]) <= 20


def test_api_suggestions(client):
    payload = client.get("/api/saran?q=bef").get_json()
    assert payload["query"] == "bef"
    assert any(item["title"] == "Before Sunrise" for item in payload["results"])


def test_api_movie_detail(client):
    payload = client.get("/api/film/76").get_json()
    assert payload["title"] == "Before Sunrise"
    assert payload["tmdb_id"] == 76
    assert payload["genres"]


def test_api_movie_missing(client):
    response = client.get("/api/film/999999999")
    assert response.status_code == 404
    assert response.get_json()["error"]


def test_api_recommendations(client):
    payload = client.get("/api/rekomendasi/76?limit=3").get_json()
    assert payload["count"] == 3
    first = payload["results"][0]
    assert first["title"] == "Before Sunset"
    assert 0 < first["score"] <= 1
    assert first["reasons"]
    assert set(first["contributions"]) == {"genres", "keywords", "cast", "director", "overview"}


def test_api_recommendations_missing_movie(client):
    response = client.get("/api/rekomendasi/999999999")
    assert response.status_code == 404


def test_api_stats(client):
    payload = client.get("/api/statistik").get_json()
    assert payload["dataset"]["films"] == 4767
    assert payload["model"]["movie_count"] == 4767
    assert payload["evaluation"]["movielens"]["users"] > 0


def test_end_to_end_search_to_recommendation(client):
    search_page = client.get("/cari?q=Before+Sunrise").get_data(as_text=True)
    match = re.search(r'href="(/film/\d+)"', search_page)
    assert match is not None
    detail_path = match.group(1)
    assert detail_path == "/film/76"

    detail_page = client.get(detail_path).get_data(as_text=True)
    assert "Before Sunset" in detail_page

    api = client.get("/api/rekomendasi/76?limit=5").get_json()
    api_titles = [item["title"] for item in api["results"]]
    assert "Before Sunset" in api_titles
    assert "Before Sunset" in detail_page


def test_poster_url_filter_rejects_untrusted_paths(app):
    poster_url = app.jinja_env.filters["poster_url"]
    with app.app_context():
        assert poster_url("/abc.jpg") == "https://image.tmdb.org/t/p/w342/abc.jpg"
        assert poster_url("/abc.jpg", "w500") == "https://image.tmdb.org/t/p/w500/abc.jpg"
        assert poster_url("abc.jpg") is None
        assert poster_url("/../secret.jpg") is None
        assert poster_url(None) is None


def test_poster_url_and_csp_follow_configured_image_host(app):
    original = app.config["TMDB_IMAGE_BASE"]
    app.config["TMDB_IMAGE_BASE"] = "https://images.example.com/t/p"
    try:
        with app.app_context():
            poster_url = app.jinja_env.filters["poster_url"]
            assert poster_url("/abc.jpg") == "https://images.example.com/t/p/w342/abc.jpg"
        response = app.test_client().get("/")
    finally:
        app.config["TMDB_IMAGE_BASE"] = original
    policy = response.headers["Content-Security-Policy"]
    assert "img-src 'self' https://images.example.com data:" in policy


def test_decimal_and_percent_filters(app):
    decimal = app.jinja_env.filters["decimal_id"]
    percent = app.jinja_env.filters["pct"]
    assert decimal(7.5) == "7,5"
    assert decimal(2.0) == "2"
    assert percent(0.0512) == "5,12%"
    assert percent(0.03) == "3,00%"
    assert percent(None) == "Tidak tersedia"
