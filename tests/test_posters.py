from __future__ import annotations

import csv
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from pipelines import fetch_posters


def write_parquet(path: Path, ids, posters) -> Path:
    table = pa.table(
        {
            "id": pa.array(ids, type=pa.int64()),
            "poster_path": pa.array(posters, type=pa.string()),
        }
    )
    pq.write_table(table, path)
    return path


def test_catalog_ids_ignores_invalid_rows(tmp_path):
    source = tmp_path / "tmdb.csv"
    with source.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "title"])
        writer.writerow(["11", "Star Wars"])
        writer.writerow(["", "Broken"])
        writer.writerow(["not-a-number", "Broken"])
        writer.writerow(["12", "Finding Nemo"])
    assert fetch_posters.catalog_ids(source) == {11, 12}


def test_read_poster_paths_matches_by_id_and_rejects_unsafe_paths(tmp_path):
    first = write_parquet(
        tmp_path / "a.parquet",
        [11, 12, 13],
        ["/star-wars.jpg", None, "/../escape.jpg"],
    )
    second = write_parquet(tmp_path / "b.parquet", [14, 999], ["/nemo.jpg", "/other.jpg"])
    wanted = {11, 12, 13, 14}
    posters, scanned = fetch_posters.read_poster_paths([first, second], wanted)
    assert scanned == 5
    assert posters == {11: "/star-wars.jpg", 14: "/nemo.jpg"}


def test_read_poster_paths_keeps_first_match(tmp_path):
    path = write_parquet(tmp_path / "a.parquet", [11, 11], ["/first.jpg", "/second.jpg"])
    posters, _ = fetch_posters.read_poster_paths([path], {11})
    assert posters[11] == "/first.jpg"


def test_read_overrides_keeps_safe_catalogue_paths(tmp_path):
    path = tmp_path / "overrides.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["tmdb_id", "poster_path"])
        writer.writerow(["11", "/fixed.jpg"])
        writer.writerow(["12", "/../escape.jpg"])
        writer.writerow(["13", "fixed.jpg"])
        writer.writerow(["999", "/other.jpg"])
        writer.writerow(["", "/blank.jpg"])
    assert fetch_posters.read_overrides(path, {11, 12, 13}) == {11: "/fixed.jpg"}


def test_read_overrides_returns_empty_without_file(tmp_path):
    assert fetch_posters.read_overrides(tmp_path / "missing.csv", {11}) == {}


def test_validate_counts_http_status(monkeypatch):
    class Response:
        def __init__(self, status: int) -> None:
            self.status_code = status

        def close(self) -> None:
            pass

    def fake_get(url, **kwargs):
        if url.endswith("/ok.jpg"):
            return Response(200)
        return Response(404)

    monkeypatch.setattr(fetch_posters.requests, "get", fake_get)
    result = fetch_posters.validate({1: "/ok.jpg", 2: "/gone.jpg"}, 2, 42)
    assert result["checked"] == 2
    assert result["ok"] == 1
    assert result["failed"] == 1


def test_validate_can_be_disabled():
    result = fetch_posters.validate({1: "/a.jpg"}, 0, 42)
    assert result == {"checked": 0, "ok": 0, "failed": 0, "sample": []}


def test_validate_handles_network_errors(monkeypatch):
    def explode(url, **kwargs):
        raise fetch_posters.requests.RequestException("offline")

    monkeypatch.setattr(fetch_posters.requests, "get", explode)
    result = fetch_posters.validate({1: "/a.jpg"}, 1, 42)
    assert result["failed"] == 1
    assert result["sample"][0]["status"] == 0


def test_sha256_matches_known_digest(tmp_path):
    path = tmp_path / "value.txt"
    path.write_text("reelmatch", encoding="utf-8")
    assert (
        fetch_posters.sha256(path)
        == "b3a8f27ab97829f98555635c3980bcbe0ddb5e2da2e1cd8822abbbf8a249b7ff"
    )
