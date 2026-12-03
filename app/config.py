from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
ARTIFACTS_DIR = BASE_DIR / "artifacts"


class Config:
    DATABASE = os.getenv("REELMATCH_DATABASE", str(PROCESSED_DIR / "reelmatch.db"))
    MODEL_DIR = os.getenv("REELMATCH_MODEL_DIR", str(PROCESSED_DIR / "model"))
    ARTIFACTS_DIR = os.getenv("REELMATCH_ARTIFACTS_DIR", str(ARTIFACTS_DIR))

    SITE_NAME = "ReelMatch"
    SITE_TAGLINE = "Katalog film dengan rekomendasi berbasis isi."
    SITE_DESCRIPTION = (
        "Cari film yang mirip dari satu judul. ReelMatch membandingkan genre, "
        "kata kunci, pemain, sutradara, dan sinopsis."
    )
    TMDB_IMAGE_BASE = os.getenv(
        "REELMATCH_TMDB_IMAGE_BASE", "https://image.tmdb.org/t/p"
    )
    TMDB_URL = "https://www.themoviedb.org"
    TMDB_ATTRIBUTION = "This product uses the TMDb API but is not endorsed or certified by TMDb."
    DATASET_URL = "https://www.kaggle.com/datasets/tmdb/tmdb-movie-metadata"
    MOVIELENS_URL = "https://grouplens.org/datasets/movielens/latest/"

    PER_PAGE = 18
    MIN_VOTE_COUNT = 25
    MIN_SCORE = 0.05
    FEATURED_PICKS = (
        "Spirited Away",
        "Before Sunrise",
        "Whiplash",
        "The Grand Budapest Hotel",
        "Mad Max: Fury Road",
    )
    HOME_RAILS = ("Animation", "Crime", "Science Fiction")

    SEND_FILE_MAX_AGE_DEFAULT = 60 * 60 * 24 * 30
    MAX_CONTENT_LENGTH = 1024 * 64
    JSON_SORT_KEYS = False
