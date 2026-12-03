"""Refresh poster paths from a current TMDb-derived dataset.

The 2017 Kaggle mirror stores poster paths that TMDb has since deleted, so many
of them return 404 from ``image.tmdb.org``. This script reads a current TMDb
metadata mirror published on Hugging Face, keeps only the two columns it needs
(``id`` and ``poster_path``), and writes a small local mapping for the catalog.

It never downloads poster images. The web app keeps using the TMDb image CDN
directly, as required by the project brief.

Usage:
    .venv/Scripts/python.exe pipelines/fetch_posters.py
    .venv/Scripts/python.exe pipelines/fetch_posters.py --validate 0
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow.parquet as pq
import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RAW_DIR = ROOT / "data" / "raw"
ARTIFACTS_DIR = ROOT / "artifacts"
PARQUET_DIR = RAW_DIR / "hf"
OVERRIDES = RAW_DIR / "poster_overrides.csv"

DATASET = "ada-datadruids/full_tmdb_movies_dataset"
REVISION = "refs%2Fconvert%2Fparquet"
FILES = ("0000.parquet", "0001.parquet")
PARQUET_URL = (
    "https://huggingface.co/datasets/{dataset}/resolve/{revision}/default/train/{name}"
)
IMAGE_BASE = "https://image.tmdb.org/t/p/w342"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(name: str) -> Path:
    target = PARQUET_DIR / name
    if target.exists() and target.stat().st_size > 0:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    url = PARQUET_URL.format(dataset=DATASET, revision=REVISION, name=name)
    print(f"downloading {url}")
    with requests.get(url, stream=True, timeout=120) as response:
        response.raise_for_status()
        with target.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)
    return target


def catalog_ids(source: Path) -> set[int]:
    """Return the TMDb IDs of the catalogue source, before any filtering."""
    frame = pd.read_csv(source, usecols=["id"], dtype={"id": str}, on_bad_lines="skip")
    ids = pd.to_numeric(frame["id"], errors="coerce").dropna()
    return {int(value) for value in ids}


def read_poster_paths(files: list[Path], wanted: set[int]) -> tuple[dict[int, str], int]:
    posters: dict[int, str] = {}
    scanned = 0
    for path in files:
        table = pq.read_table(path, columns=["id", "poster_path"])
        ids = table.column("id").to_pylist()
        paths = table.column("poster_path").to_pylist()
        scanned += len(ids)
        for tmdb_id, poster_path in zip(ids, paths):
            if tmdb_id is None or int(tmdb_id) not in wanted:
                continue
            text = str(poster_path or "").strip()
            if text.startswith("/") and ".." not in text:
                posters.setdefault(int(tmdb_id), text)
        print(f"  {path.name}: {len(ids):,} rows scanned")
    return posters, scanned


def read_overrides(path: Path, wanted: set[int]) -> dict[int, str]:
    """Read manual poster fixes for catalogue IDs the mirror left empty.

    Each row is ``tmdb_id,poster_path``. Rows outside the catalogue or with an
    unsafe path are ignored, and an override always wins over the mirror.
    """
    if not path.exists():
        return {}
    overrides: dict[int, str] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                tmdb_id = int((row.get("tmdb_id") or "").strip())
            except ValueError:
                continue
            if tmdb_id not in wanted:
                continue
            text = (row.get("poster_path") or "").strip()
            if text.startswith("/") and ".." not in text:
                overrides[tmdb_id] = text
    return overrides


def validate(posters: dict[int, str], sample_size: int, seed: int) -> dict[str, Any]:
    if sample_size <= 0:
        return {"checked": 0, "ok": 0, "failed": 0, "sample": []}
    rng = random.Random(seed)
    ids = sorted(posters)
    chosen = rng.sample(ids, min(sample_size, len(ids)))
    checked: list[dict[str, Any]] = []
    ok = 0
    for tmdb_id in chosen:
        url = IMAGE_BASE + posters[tmdb_id]
        try:
            response = requests.get(url, stream=True, timeout=20)
            status = response.status_code
            response.close()
        except requests.RequestException:
            status = 0
        ok += int(status == 200)
        checked.append({"tmdb_id": tmdb_id, "status": status})
    return {
        "checked": len(chosen),
        "ok": ok,
        "failed": len(chosen) - ok,
        "sample": checked,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh poster paths by TMDb ID.")
    parser.add_argument("--validate", type=int, default=30, help="Poster URLs to test (0 disables).")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    started = time.perf_counter()
    source = RAW_DIR / "tmdb_5000_movies.csv"
    if not source.exists():
        raise SystemExit(f"Source not found: {source}. Run pipelines/download_data.py first.")

    wanted = catalog_ids(source)
    files = [download(name) for name in FILES]
    posters, scanned = read_poster_paths(files, wanted)
    overrides = read_overrides(OVERRIDES, wanted)
    posters.update(overrides)
    print(
        f"catalog: {len(wanted):,} films, matched posters: {len(posters):,}"
        f" ({len(overrides)} manual override)"
    )

    target = RAW_DIR / "poster_paths.csv"
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["tmdb_id", "poster_path"])
        for tmdb_id in sorted(posters):
            writer.writerow([tmdb_id, posters[tmdb_id]])

    validation = validate(posters, args.validate, args.seed)
    print(
        f"validation: {validation['ok']}/{validation['checked']} URLs returned 200"
        if validation["checked"]
        else "validation skipped"
    )

    payload = {
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {
            "dataset": DATASET,
            "url": f"https://huggingface.co/datasets/{DATASET}",
            "license": "ODC-By (metadata mirror); images served by TMDb",
            "files": [
                {"name": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)}
                for path in files
            ],
            "rows_scanned": scanned,
        },
        "catalog_movies": len(wanted),
        "posters_matched": len(posters),
        "overrides_applied": len(overrides),
        "poster_coverage": round(len(posters) / len(wanted), 4) if wanted else 0.0,
        "validation": validation,
        "output": {
            "path": str(target.relative_to(ROOT)),
            "rows": len(posters),
            "sha256": sha256(target),
        },
        "runtime_seconds": round(time.perf_counter() - started, 2),
    }
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    artifact = ARTIFACTS_DIR / "poster_refresh.json"
    artifact.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {target} and {artifact} in {payload['runtime_seconds']}s")


if __name__ == "__main__":
    main()
