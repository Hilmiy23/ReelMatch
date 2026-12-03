"""Content-based recommender over field-level TF-IDF blocks.

The score for a pair of films is

    S(q, c) = sum_f weight_f * cos_f(q, c) / sum_f weight_f

Each cos_f is a cosine similarity in that field's own TF-IDF space. Because the
weights form a weighted average, the score stays in [0, 1] and each field can be
reported as a share of the total score.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
from scipy import sparse

from app.services.features import as_list, shared_display


class Recommender:
    def __init__(
        self,
        blocks: dict[str, sparse.csr_matrix],
        movie_ids: list[int],
        meta: dict[str, Any],
        movies: dict[int, dict[str, Any]],
        min_vote_count: int = 25,
        min_score: float = 0.05,
    ) -> None:
        self.blocks = blocks
        self.movie_ids = movie_ids
        self.meta = meta
        self.movies = movies
        self.min_vote_count = min_vote_count
        self.min_score = min_score
        self.id_to_row = {tmdb_id: index for index, tmdb_id in enumerate(movie_ids)}
        self.weights = {key: float(value) for key, value in meta["weights"].items()}
        self.total_weight = sum(self.weights.values()) or 1.0
        self.fields = meta.get("fields", [])
        self.vote_counts = np.array(
            [int(movies.get(tmdb_id, {}).get("vote_count") or 0) for tmdb_id in movie_ids],
            dtype=np.int64,
        )
        for field, block in blocks.items():
            if block.shape[0] != len(movie_ids):
                raise ValueError(
                    f"Block '{field}' has {block.shape[0]} rows, expected {len(movie_ids)}."
                )

    @classmethod
    def load(
        cls,
        model_dir: str | Path,
        movies: dict[int, dict[str, Any]],
        min_vote_count: int = 25,
        min_score: float = 0.05,
    ) -> "Recommender":
        target = Path(model_dir)
        movie_ids = [
            int(value)
            for value in json.loads((target / "movie_ids.json").read_text(encoding="utf-8"))
        ]
        meta = json.loads((target / "feature_space.json").read_text(encoding="utf-8"))
        blocks = {
            field: sparse.load_npz(target / f"block_{field}.npz").tocsr()
            for field in meta["weights"]
        }
        return cls(
            blocks,
            movie_ids,
            meta,
            movies,
            min_vote_count=min_vote_count,
            min_score=min_score,
        )

    def field_scores(self, row: int) -> dict[str, np.ndarray]:
        scores: dict[str, np.ndarray] = {}
        for field, block in self.blocks.items():
            query = block.getrow(row)
            if query.nnz == 0:
                scores[field] = np.zeros(len(self.movie_ids), dtype=np.float32)
            else:
                scores[field] = (query @ block.T).toarray().ravel()
        return scores

    def score_row(self, row: int) -> np.ndarray:
        total = np.zeros(len(self.movie_ids), dtype=np.float32)
        for field, scores in self.field_scores(row).items():
            total += float(self.weights[field]) * scores
        return total / self.total_weight

    def pair_field_cosine(self, row: int, other_row: int) -> dict[str, float]:
        result: dict[str, float] = {}
        for field, block in self.blocks.items():
            left = block.getrow(row)
            if left.nnz == 0:
                result[field] = 0.0
                continue
            result[field] = float(left.dot(block.getrow(other_row).T).toarray().ravel()[0])
        return result

    def _ordered_candidates(self, scores: np.ndarray, row: int) -> np.ndarray:
        # Higher score first; vote_count only breaks exact ties.
        order = np.lexsort((-self.vote_counts, -scores))
        return order[order != row]

    def recommend(self, tmdb_id: int, limit: int = 8) -> list[dict[str, Any]]:
        row = self.id_to_row.get(int(tmdb_id))
        if row is None:
            return []
        scores = self.score_row(row)
        results: list[dict[str, Any]] = []
        for candidate in self._ordered_candidates(scores, row):
            candidate = int(candidate)
            score = float(scores[candidate])
            if score < self.min_score:
                break
            candidate_id = self.movie_ids[candidate]
            movie = self.movies.get(candidate_id)
            if movie is None:
                continue
            if self.min_vote_count and int(movie.get("vote_count") or 0) < self.min_vote_count:
                continue
            explanation = self.explain(int(tmdb_id), candidate_id)
            results.append(
                {
                    **movie,
                    "score": round(score, 4),
                    "score_pct": round(score * 100, 1),
                    "reasons": explanation["reasons"],
                    "shared": explanation["shared"],
                    "contributions": explanation["contributions"],
                    "field_cosine": explanation["field_cosine"],
                }
            )
            if len(results) >= limit:
                break
        return results

    def recommend_ids(
        self,
        tmdb_id: int,
        limit: int = 10,
        apply_quality: bool = True,
        min_score: float | None = None,
    ) -> list[tuple[int, float]]:
        row = self.id_to_row.get(int(tmdb_id))
        if row is None:
            return []
        scores = self.score_row(row)
        floor = self.min_score if min_score is None else min_score
        results: list[tuple[int, float]] = []
        for candidate in self._ordered_candidates(scores, row):
            candidate = int(candidate)
            score = float(scores[candidate])
            if score < floor:
                break
            candidate_id = self.movie_ids[candidate]
            movie = self.movies.get(candidate_id)
            if movie is None:
                continue
            if apply_quality and self.min_vote_count and int(movie.get("vote_count") or 0) < self.min_vote_count:
                continue
            results.append((candidate_id, score))
            if len(results) >= limit:
                break
        return results

    def explain(self, query_id: int, candidate_id: int) -> dict[str, Any]:
        query = self.movies.get(int(query_id))
        candidate = self.movies.get(int(candidate_id))
        row = self.id_to_row.get(int(query_id))
        other_row = self.id_to_row.get(int(candidate_id))
        if query is None or candidate is None or row is None or other_row is None:
            return {"reasons": [], "shared": {}, "contributions": {}, "field_cosine": {}}

        shared = {
            "genres": shared_display(as_list(query.get("genres")), as_list(candidate.get("genres")), 3),
            "keywords": shared_display(
                as_list(query.get("keywords")), as_list(candidate.get("keywords")), 3
            ),
            "cast": shared_display(
                as_list(query.get("cast"))[:3], as_list(candidate.get("cast"))[:3], 3
            ),
            "director": (
                [query.get("director")]
                if query.get("director") and query.get("director") == candidate.get("director")
                else []
            ),
        }
        field_cosine = self.pair_field_cosine(row, other_row)
        contributions = {
            field: round(float(self.weights[field]) * value / self.total_weight, 4)
            for field, value in field_cosine.items()
        }

        reasons: list[tuple[str, str]] = []
        if shared["genres"]:
            reasons.append(("genres", "Genre sama: " + ", ".join(shared["genres"])))
        if shared["keywords"]:
            reasons.append(("keywords", "Kata kunci sama: " + ", ".join(shared["keywords"])))
        if shared["cast"]:
            reasons.append(("cast", "Pemain sama: " + ", ".join(shared["cast"])))
        if shared["director"]:
            reasons.append(("director", "Sutradara sama: " + shared["director"][0]))
        if field_cosine.get("overview", 0) >= 0.12:
            reasons.append(("overview", "Sinopsis dan tema mirip"))

        reasons.sort(key=lambda item: contributions.get(item[0], 0), reverse=True)
        reason_text = [text for _, text in reasons[:3]]
        if not reason_text:
            reason_text = ["Kemiripan berasal dari gabungan sinopsis dan tema."]

        return {
            "reasons": reason_text,
            "shared": shared,
            "contributions": contributions,
            "field_cosine": {key: round(value, 4) for key, value in field_cosine.items()},
        }

    def model_info(self) -> dict[str, Any]:
        return {
            "movie_count": len(self.movie_ids),
            "weights": self.weights,
            "weight_total": self.total_weight,
            "fields": self.fields,
            "blocks": {
                field: {
                    "shape": list(block.shape),
                    "nnz": int(block.nnz),
                }
                for field, block in self.blocks.items()
            },
            "min_vote_count": self.min_vote_count,
            "min_score": self.min_score,
        }
