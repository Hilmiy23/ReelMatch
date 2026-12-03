# API

ReelMatch menyediakan lima endpoint JSON tanpa autentikasi. Semua respons memakai `application/json; charset=utf-8`. API ini dipakai oleh halaman web dan bisa dipanggil langsung untuk kebutuhan demonstrasi.

Base URL pengembangan: `http://127.0.0.1:5000`

## Ringkasan

| Endpoint | Kegunaan |
| --- | --- |
| `GET /api/cari` | Cari film berdasarkan judul, sutradara, atau pemain |
| `GET /api/saran` | Saran judul untuk pelengkapan otomatis |
| `GET /api/film/<tmdb_id>` | Metadata lengkap satu film |
| `GET /api/rekomendasi/<tmdb_id>` | Rekomendasi beserta skor dan alasan |
| `GET /api/statistik` | Statistik dataset, model, dan evaluasi |

Bila terjadi kesalahan, body berisi `{"error": "pesan"}` dengan status yang sesuai.

## GET /api/cari

Parameter:

| Nama | Tipe | Wajib | Default | Keterangan |
| --- | --- | --- | --- | --- |
| `q` | string | Ya | | Kata kunci pencarian |
| `limit` | integer | Tidak | 8 | Jumlah hasil, dibatasi 1 sampai 20 |
| `genre` | string | Tidak | | Nama genre persis, misalnya `Animation` |
| `dekade` | integer | Tidak | | Tahun awal dekade, misalnya `1990` |

Pencarian memakai FTS5 dengan awalan kata. Bila tidak ada hasil, server mencoba pencocokan sebagian. Hasil judul persis ditempatkan paling depan.

Contoh:

```http
GET /api/cari?q=before&limit=3
```

```json
{
  "query": "before",
  "count": 232,
  "results": [
    {
      "tmdb_id": 132344,
      "title": "Before Midnight",
      "year": 2013,
      "director": "Richard Linklater",
      "genres": ["Romance", "Drama"],
      "poster_path": "/qbGKJmNUroDz75kh5Oafoall89e.jpg"
    },
    {
      "tmdb_id": 76,
      "title": "Before Sunrise",
      "year": 1995,
      "director": "Richard Linklater",
      "genres": ["Drama", "Romance"],
      "poster_path": "/kf1Jb1c2JAOqjuzA3H4oDM263uB.jpg"
    },
    {
      "tmdb_id": 80,
      "title": "Before Sunset",
      "year": 2004,
      "director": "Richard Linklater",
      "genres": ["Drama", "Romance"],
      "poster_path": "/gycdE1ARByGQcK4fYR2mgpU6OO.jpg"
    }
  ]
}
```

`count` adalah total kecocokan di database, bukan jumlah item yang dikembalikan. `results` dipotong sesuai `limit`.

Kesalahan:

| Status | Kondisi |
| --- | --- |
| 400 | Parameter `q` kosong |

## GET /api/saran

Parameter:

| Nama | Tipe | Wajib | Default | Keterangan |
| --- | --- | --- | --- | --- |
| `q` | string | Tidak | | Awalan judul |
| `limit` | integer | Tidak | 8 | Jumlah saran, dibatasi 1 sampai 12 |

Bila `q` kosong, respons berisi daftar kosong, bukan error.

Contoh:

```http
GET /api/saran?q=before&limit=3
```

```json
{
  "query": "before",
  "results": [
    {
      "tmdb_id": 132344,
      "title": "Before Midnight",
      "year": 2013,
      "director": "Richard Linklater"
    },
    {
      "tmdb_id": 76,
      "title": "Before Sunrise",
      "year": 1995,
      "director": "Richard Linklater"
    },
    {
      "tmdb_id": 80,
      "title": "Before Sunset",
      "year": 2004,
      "director": "Richard Linklater"
    }
  ]
}
```

## GET /api/film/<tmdb_id>

Mengembalikan satu baris katalog lengkap. Daftar `cast`, `genres`, `keywords`, dan `countries` berupa array. `poster_path` berupa path relatif TMDb, bukan URL penuh.

Contoh:

```http
GET /api/film/76
```

```json
{
  "tmdb_id": 76,
  "imdb_id": "tt0112471",
  "title": "Before Sunrise",
  "original_title": "Before Sunrise",
  "year": 1995,
  "release_date": "1995-01-27",
  "runtime": 105,
  "overview": "A dialogue marathon of a film, this fairytale love story of an American boy and French girl. During a day and a night together in Vienna their two hearts collide.",
  "tagline": "Can the greatest romance of your life last only one night?",
  "poster_path": "/kf1Jb1c2JAOqjuzA3H4oDM263uB.jpg",
  "vote_average": 7.7,
  "vote_count": 959,
  "popularity": 23.6726,
  "original_language": "en",
  "director": "Richard Linklater",
  "cast": ["Ethan Hawke", "Julie Delpy", "Andrea Eckert", "Hanno Pöschl", "Karl Bruckschwaiger"],
  "genres": ["Drama", "Romance"],
  "keywords": ["dialogue", "sunrise", "talking", "soulmates", "walking"],
  "countries": ["Austria", "Switzerland", "United States of America"],
  "model_row": 29
}
```

Array `keywords` dipotong pada contoh ini. Respons sebenarnya memuat seluruh kata kunci film.

Kesalahan:

| Status | Kondisi |
| --- | --- |
| 404 | `tmdb_id` tidak ada di katalog |

## GET /api/rekomendasi/<tmdb_id>

Parameter:

| Nama | Tipe | Wajib | Default | Keterangan |
| --- | --- | --- | --- | --- |
| `limit` | integer | Tidak | 8 | Jumlah rekomendasi, dibatasi 1 sampai 20 |

Skor adalah rata-rata berbobot cosine dari lima bidang. `contributions` berisi kontribusi tiap bidang sebagai pecahan dari skor akhir, bukan persen. Jumlah seluruh kontribusi sama dengan `score`.

Contoh:

```http
GET /api/rekomendasi/76?limit=2
```

```json
{
  "tmdb_id": 76,
  "count": 2,
  "results": [
    {
      "tmdb_id": 80,
      "title": "Before Sunset",
      "year": 2004,
      "score": 0.6612,
      "score_pct": 66.1,
      "reasons": [
        "Genre sama: Drama, Romance",
        "Sutradara sama: Richard Linklater",
        "Kata kunci sama: dialogue, talking, soulmates"
      ],
      "contributions": {
        "genres": 0.2667,
        "director": 0.1333,
        "keywords": 0.1181,
        "cast": 0.1145,
        "overview": 0.0287
      }
    },
    {
      "tmdb_id": 132344,
      "title": "Before Midnight",
      "year": 2013,
      "score": 0.5282,
      "score_pct": 52.8,
      "reasons": [
        "Genre sama: Drama, Romance",
        "Sutradara sama: Richard Linklater",
        "Pemain sama: Ethan Hawke, Julie Delpy"
      ],
      "contributions": {
        "genres": 0.2667,
        "director": 0.1333,
        "cast": 0.1145,
        "overview": 0.0137,
        "keywords": 0.0
      }
    }
  ]
}
```

Kandidat hanya berisi film dengan minimal 25 suara TMDb dan skor minimal 0,05. Film kueri tidak pernah masuk hasil.

Kesalahan:

| Status | Kondisi |
| --- | --- |
| 404 | Film tidak ada di katalog |
| 503 | Artefak model belum tersedia |

## GET /api/statistik

Menggabungkan `artifacts/dataset_stats.json`, `artifacts/model_stats.json`, dan `artifacts/evaluation.json`. Bila model sudah dimuat, bagian `model` berasal dari objek model yang sedang berjalan.

Contoh (dipotong):

```json
{
  "dataset": {
    "films": 4767,
    "year_min": 1916,
    "year_max": 2017,
    "poster_coverage": 0.9948,
    "genres": 20,
    "languages": 37
  },
  "model": {
    "movie_count": 4767,
    "weights": {
      "genres": 2.0,
      "keywords": 2.0,
      "cast": 1.5,
      "director": 1.0,
      "overview": 1.0
    },
    "weight_total": 7.5,
    "min_vote_count": 25,
    "min_score": 0.05,
    "blocks": {
      "genres": {"shape": [4767, 20], "nnz": 12144},
      "keywords": {"shape": [4767, 9800], "nnz": 36152},
      "cast": {"shape": [4767, 5649], "nnz": 14197},
      "director": {"shape": [4767, 2400], "nnz": 4767},
      "overview": {"shape": [4767, 17359], "nnz": 134964}
    }
  },
  "evaluation": {
    "intrinsic": {
      "sample": 200,
      "genre_coherence": 0.841,
      "keyword_coherence": 0.0684,
      "diversity": 0.7396,
      "coverage": 0.3669
    }
  }
}
```

Bagian `evaluation.movielens` juga disertakan lengkap, termasuk perbandingan bobot dan baseline popularitas.

## Catatan teknis

- Header `Content-Security-Policy` membatasi `script-src` dan `style-src` ke origin sendiri. Tidak ada skrip inline.
- `img-src` mengizinkan origin yang dikonfigurasi lewat `REELMATCH_TMDB_IMAGE_BASE` dan `data:`.
- Tidak ada CORS. API ditujukan untuk origin yang sama.
- Tidak ada rate limit di server pengembangan. Untuk produksi, tambahkan pembatasan di reverse proxy.
- Koneksi SQLite dibuka per request dan ditutup otomatis oleh teardown Flask. Mode `query_only` diaktifkan agar route tidak menulis ke database.
