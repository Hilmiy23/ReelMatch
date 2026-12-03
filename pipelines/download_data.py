"""Download the raw datasets with pinned URLs and SHA-256 checks.

Run from the project root:
    .venv\\Scripts\\python.exe pipelines/download_data.py
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"

SOURCES = [
    {
        "name": "tmdb_5000_movies.csv",
        "url": "https://raw.githubusercontent.com/rengalv/Movies-Data-Analysis-Grab-a-Popcorn/master/tmdb_5000_movies.csv",
        "sha256": "1e0584a8dd374120e4ed4f2b81f0d2bd0eb95a554708e4a350d00ed5c46d2825",
        "note": "TMDB 5000 metadata, mirror of the Kaggle release.",
    },
    {
        "name": "tmdb_5000_credits.csv",
        "url": "https://raw.githubusercontent.com/PrabhjotSinghUbhi/Movie-Recommendation-System/main/tmdb_5000_credits.csv",
        "sha256": "9d0050599ff88d40366c4841204b1489862bca346bfa46c20b05a65d14508435",
        "note": "TMDB 5000 cast and crew.",
    },
    {
        "name": "movies_metadata.csv",
        "url": "https://raw.githubusercontent.com/davideiacobs/-Movie-Genres-Classification-from-their-Poster-Image-using-CNNs/master/movies_metadata.csv",
        "sha256": "11e3bf6e475960fc96737b1c5d7598087f87a720e7388d9bff9b19294622b92e",
        "note": "The Movies Dataset metadata, used only for poster_path enrichment.",
    },
    {
        "name": "ml-latest-small.zip",
        "url": "https://files.grouplens.org/datasets/movielens/ml-latest-small.zip",
        "sha256": "696d65a3dfceac7c45750ad32df2c259311949efec81f0f144fdfb91ebc9e436",
        "note": "MovieLens latest small, used for offline evaluation only.",
    },
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(source: dict, force: bool = False) -> Path:
    target = RAW_DIR / source["name"]
    if target.exists() and not force:
        current = sha256(target)
        if current == source["sha256"]:
            print(f"ok      {target.name} (already present)")
            return target
        print(f"stale   {target.name}, downloading again")
    print(f"fetch   {source['name']} <- {source['url']}")
    with requests.get(source["url"], stream=True, timeout=120, headers={"User-Agent": "ReelMatch/1.0"}) as response:
        response.raise_for_status()
        temporary = target.with_suffix(target.suffix + ".part")
        with temporary.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)
        temporary.replace(target)
    actual = sha256(target)
    if actual != source["sha256"]:
        target.unlink(missing_ok=True)
        raise SystemExit(f"Checksum mismatch for {target.name}: {actual}")
    print(f"saved   {target.name} ({target.stat().st_size:,} bytes)")
    return target


def extract_movielens() -> None:
    archive = RAW_DIR / "ml-latest-small.zip"
    target = RAW_DIR / "ml-latest-small"
    if (target / "links.csv").exists() and (target / "ratings.csv").exists():
        print("ok      ml-latest-small/ (already extracted)")
        return
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        for member in bundle.infolist():
            destination = (RAW_DIR / member.filename).resolve()
            if RAW_DIR.resolve() not in destination.parents and destination != RAW_DIR.resolve():
                raise SystemExit(f"Unsafe zip member: {member.filename}")
            bundle.extract(member, RAW_DIR)
    print("ok      ml-latest-small/ extracted")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Download even when the checksum matches.")
    args = parser.parse_args()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for source in SOURCES:
        download(source, force=args.force)
    extract_movielens()
    print("\nRaw data is ready in data/raw.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
