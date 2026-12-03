"""Feature engineering for the content-based recommender.

Each field is vectorised separately with TF-IDF, L2-normalised, and kept as its
own block. The final similarity is a weighted average of the per-field cosine
similarities. Keeping the blocks separate matters: concatenating them and taking
one cosine lets a field with few tokens (for example two genres) dominate the
score. A weighted average gives every field the influence its weight declares.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

import joblib
import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

MODEL_VERSION = 2


@dataclass(frozen=True)
class FieldSpec:
    name: str
    weight: float
    kind: str
    label: str
    description: str


FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec(
        "genres",
        2.0,
        "categorical",
        "Genre",
        "Penanda paling eksplisit dan paling stabil di katalog.",
    ),
    FieldSpec(
        "keywords",
        2.0,
        "categorical",
        "Kata kunci",
        "Tema yang lebih spesifik daripada genre, misalnya time travel atau heist.",
    ),
    FieldSpec(
        "cast",
        1.5,
        "categorical",
        "Pemain",
        "Tiga nama teratas. Aktor yang sama menghubungkan film yang berbeda.",
    ),
    FieldSpec(
        "director",
        1.0,
        "categorical",
        "Sutradara",
        "Satu nama. Sinyal gaya yang lebih sempit daripada genre.",
    ),
    FieldSpec(
        "overview",
        1.0,
        "text",
        "Sinopsis",
        "Bahasa alami dari ringkasan resmi TMDb.",
    ),
)

DEFAULT_WEIGHTS: dict[str, float] = {field.name: field.weight for field in FIELDS}
FIELD_BY_NAME = {field.name: field for field in FIELDS}
WEIGHT_TOTAL = sum(DEFAULT_WEIGHTS.values())


def normalize_term(value: Any) -> str:
    """Turn a label into one TF-IDF token, keeping multiword terms together."""

    text = str(value or "").strip()
    if not text:
        return ""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    folded = folded.lower()
    folded = re.sub(r"[^a-z0-9]+", "_", folded).strip("_")
    if folded:
        return folded
    # Names that do not survive the ASCII fold still need a stable token.
    return re.sub(r"[^\w]+", "_", text.lower(), flags=re.UNICODE).strip("_")


def as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            try:
                value = json.loads(stripped)
            except (TypeError, ValueError):
                return [stripped]
        else:
            return [stripped]
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    result: list[str] = []
    for item in value:
        if isinstance(item, dict):
            item = item.get("name") or item.get("title")
        text = str(item or "").strip()
        if text:
            result.append(text)
    return result


def _slug_list(values: Iterable[str]) -> str:
    tokens: list[str] = []
    seen: set[str] = set()
    for value in values:
        token = normalize_term(value)
        if token and token not in seen:
            seen.add(token)
            tokens.append(token)
    return " ".join(tokens)


def movie_document(movie: dict[str, Any], field: str) -> str:
    if field == "genres":
        return _slug_list(as_list(movie.get("genres")))
    if field == "keywords":
        return _slug_list(as_list(movie.get("keywords")))
    if field == "cast":
        return _slug_list(as_list(movie.get("cast"))[:3])
    if field == "director":
        director = movie.get("director")
        if isinstance(director, (list, tuple)):
            director = director[0] if director else ""
        return _slug_list([str(director or "")])
    if field == "overview":
        return str(movie.get("overview") or "").strip()
    raise KeyError(f"Unknown feature field: {field}")


def _vectorizer(field: FieldSpec) -> TfidfVectorizer:
    if field.kind == "categorical":
        return TfidfVectorizer(
            lowercase=False,
            token_pattern=r"(?u)\b\w[\w_]*\b",
            sublinear_tf=True,
            norm="l2",
            dtype=np.float32,
        )
    return TfidfVectorizer(
        lowercase=True,
        stop_words="english",
        ngram_range=(1, 2),
        min_df=2,
        max_df=0.90,
        sublinear_tf=True,
        strip_accents="unicode",
        norm="l2",
        max_features=30000,
        dtype=np.float32,
    )


class FeatureSpace:
    """Fit, save, load, and score the five field-level TF-IDF spaces."""

    def __init__(self, weights: dict[str, float] | None = None) -> None:
        self.weights = {**DEFAULT_WEIGHTS, **(weights or {})}
        self.vectorizers: dict[str, TfidfVectorizer | None] = {}
        self.blocks: dict[str, sparse.csr_matrix] = {}
        self.field_order: list[str] = [field.name for field in FIELDS]

    def fit(self, movies: Sequence[dict[str, Any]]) -> "FeatureSpace":
        if not movies:
            raise ValueError("Cannot fit the feature space on an empty catalog.")

        for field in FIELDS:
            docs = [movie_document(movie, field.name) for movie in movies]
            vectorizer: TfidfVectorizer | None = None
            block: sparse.csr_matrix
            if any(value.strip() for value in docs):
                try:
                    vectorizer = _vectorizer(field)
                    block = vectorizer.fit_transform(docs).astype(np.float32)
                    block = normalize(block, norm="l2", copy=False).tocsr()
                except ValueError:
                    # Too few documents for the text vectorizer's vocabulary rules.
                    vectorizer = None
                    block = sparse.csr_matrix((len(movies), 0), dtype=np.float32)
            else:
                block = sparse.csr_matrix((len(movies), 0), dtype=np.float32)
            self.vectorizers[field.name] = vectorizer
            self.blocks[field.name] = block
        return self

    def transform(self, movies: Sequence[dict[str, Any]]) -> dict[str, sparse.csr_matrix]:
        if not self.blocks:
            raise RuntimeError("FeatureSpace is not fitted.")
        result: dict[str, sparse.csr_matrix] = {}
        for field in FIELDS:
            vectorizer = self.vectorizers.get(field.name)
            docs = [movie_document(movie, field.name) for movie in movies]
            if vectorizer is None:
                result[field.name] = sparse.csr_matrix((len(movies), 0), dtype=np.float32)
                continue
            block = vectorizer.transform(docs).astype(np.float32)
            result[field.name] = normalize(block, norm="l2", copy=False).tocsr()
        return result

    def total_weight(self) -> float:
        return sum(float(weight) for weight in self.weights.values())

    def top_terms(self, field: str, limit: int = 12) -> list[str]:
        vectorizer = self.vectorizers.get(field)
        if vectorizer is None:
            return []
        names = vectorizer.get_feature_names_out()
        idf = vectorizer.idf_
        order = np.argsort(idf)[::-1][:limit]
        return [str(names[index]) for index in order]

    def save(self, directory: str | Path) -> dict[str, Any]:
        if not self.blocks:
            raise RuntimeError("FeatureSpace is not fitted.")
        target = Path(directory)
        target.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.vectorizers, target / "vectorizers.joblib", compress=3)

        for field, block in self.blocks.items():
            sparse.save_npz(target / f"block_{field}.npz", block, compressed=True)

        meta = {
            "model_version": MODEL_VERSION,
            "fields": [
                {
                    "name": field.name,
                    "label": field.label,
                    "kind": field.kind,
                    "weight": float(self.weights[field.name]),
                    "description": field.description,
                }
                for field in FIELDS
            ],
            "weights": {key: float(value) for key, value in self.weights.items()},
            "weight_total": self.total_weight(),
            "scoring": "weighted average of per-field cosine similarities",
            "blocks": {
                field: {
                    "shape": list(block.shape),
                    "nnz": int(block.nnz),
                    "vocab_size": (
                        len(self.vectorizers[field].vocabulary_)
                        if self.vectorizers.get(field) is not None
                        else 0
                    ),
                }
                for field, block in self.blocks.items()
            },
        }
        (target / "feature_space.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return meta

    @classmethod
    def load(cls, directory: str | Path) -> "FeatureSpace":
        target = Path(directory)
        meta = json.loads((target / "feature_space.json").read_text(encoding="utf-8"))
        instance = cls(weights=meta["weights"])
        instance.vectorizers = joblib.load(target / "vectorizers.joblib")
        instance.blocks = {
            field: sparse.load_npz(target / f"block_{field}.npz").tocsr()
            for field in meta["weights"]
        }
        return instance


def display_term_map(values: Iterable[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for value in values:
        token = normalize_term(value)
        if token and token not in mapping:
            mapping[token] = str(value).strip()
    return mapping


def shared_display(left: Iterable[str], right: Iterable[str], limit: int | None = None) -> list[str]:
    left_values = as_list(list(left))
    right_values = as_list(list(right))
    right_map = display_term_map(right_values)
    left_map = display_term_map(left_values)
    shared = [display for token, display in left_map.items() if token in right_map]
    return shared[:limit] if limit is not None else shared
