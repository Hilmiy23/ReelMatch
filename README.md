# ReelMatch

Sistem rekomendasi film dengan content-based filtering untuk UAS AI Kelompok 6. Dari satu judul, ReelMatch menampilkan film lain yang mirip menurut genre, kata kunci, pemain, sutradara, dan sinopsis.

Katalog berisi 4.767 film (1916 sampai 2017) dengan cakupan poster 99,5%. Setiap rekomendasi disertai alasan yang bisa dibaca dan persentase kontribusi tiap bidang fitur.

![Beranda ReelMatch](artifacts/screenshots/home-viewport.png)

## Fitur

- Pencarian judul, judul asli, sutradara, dan pemain memakai SQLite FTS5, dengan fallback pencocokan sebagian.
- Penanganan judul ambigu: bila beberapa film punya judul persis sama, semuanya ditampilkan dengan tahun dan sutradara sebelum salah satu dibuka.
- Rekomendasi top-N dari lima ruang TF-IDF, dihitung dengan cosine similarity dan rata-rata berbobot.
- Penjelasan rekomendasi: genre, kata kunci, pemain, atau sutradara yang sama, plus kontribusi tiap bidang terhadap skor.
- Jelajah katalog dengan filter genre dan dekade, serta urutan rating, tahun, atau judul.
- Poster dari `image.tmdb.org` tanpa mengunduh file gambar, dengan `srcset`, `loading="lazy"`, dan fallback inisial untuk 25 film tanpa poster.
- API JSON untuk pencarian, saran judul, detail film, rekomendasi, dan statistik.
- Halaman "Cara kerja" yang memuat rumus, bobot, hasil evaluasi, dan keterbatasan.

## Tumpukan

| Bagian | Teknologi |
| --- | --- |
| Bahasa | Python 3.13 |
| Web | Flask 3.1, Jinja, CSS dan JavaScript tanpa build step |
| Database | SQLite dengan FTS5 |
| Model | scikit-learn TF-IDF, SciPy sparse matrix, NumPy |
| Data | pandas, pyarrow |
| Pengujian | pytest |

## Struktur proyek

```
app/
  __init__.py          app factory, filter Jinja, header keamanan
  config.py            path, bobot tampilan, pilihan beranda
  db.py                akses SQLite, pencarian FTS, filter, rail
  routes.py            halaman dan endpoint JSON
  services/
    features.py        lima ruang TF-IDF dan normalisasi
    recommender.py     skor cosine berbobot, top-N, penjelasan
pipelines/
  download_data.py     unduh data mentah dengan checksum
  fetch_posters.py     segarkan poster_path dari cermin TMDb
  build_dataset.py     bersihkan data, tulis CSV dan SQLite
  train_model.py       latih dan simpan artefak model
  evaluate.py          evaluasi intrinsik dan MovieLens
templates/             halaman Jinja
static/                CSS, JavaScript, font, favicon
tests/                 unit dan integration test
data/raw/              data mentah (tidak di-commit)
data/processed/        CSV bersih, SQLite, artefak model
artifacts/             statistik, evaluasi, tangkapan layar
docs/                  dokumentasi teknis dan diagram
```

## Menjalankan

Prasyarat: Python 3.13 dan PowerShell di Windows.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Jalankan pipeline secara berurutan dari akar proyek:

```powershell
.\.venv\Scripts\python.exe pipelines\download_data.py
.\.venv\Scripts\python.exe pipelines\fetch_posters.py
.\.venv\Scripts\python.exe pipelines\build_dataset.py
.\.venv\Scripts\python.exe pipelines\train_model.py
.\.venv\Scripts\python.exe pipelines\evaluate.py
```

`fetch_posters.py` mengunduh cermin metadata TMDb berukuran sekitar 325 MB ke `data/raw/hf/`, memindai 1.142.342 baris, lalu menulis `data/raw/poster_paths.csv`. File parquet itu boleh dihapus setelah proses selesai. Tanpa langkah ini, pipeline tetap berjalan memakai `poster_path` dari `movies_metadata.csv`, tetapi cakupan poster lebih rendah dan banyak URL lama mengembalikan 404.

Jalankan aplikasi:

```powershell
.\.venv\Scripts\python.exe -m flask --app app run --host 127.0.0.1 --port 5000
```

Buka `http://127.0.0.1:5000`.

Konfigurasi opsional dibaca dari `.env` atau environment. Salin `.env.example` bila perlu.

| Variabel | Default | Kegunaan |
| --- | --- | --- |
| `REELMATCH_DATABASE` | `data/processed/reelmatch.db` | Lokasi SQLite |
| `REELMATCH_MODEL_DIR` | `data/processed/model` | Folder artefak TF-IDF |
| `REELMATCH_ARTIFACTS_DIR` | `artifacts` | Folder statistik dan evaluasi |
| `REELMATCH_TMDB_IMAGE_BASE` | `https://image.tmdb.org/t/p` | Basis URL gambar |
| `FLASK_DEBUG` | `0` | Mode debug Flask |

Tidak ada API key yang dibutuhkan saat runtime. Poster disajikan langsung dari CDN TMDb memakai path yang sudah tersimpan.

## Pengujian

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Test mencakup feature engineering, skor dan penjelasan rekomendasi, pencarian dan filter SQLite, route serta API, validasi poster, dan evaluasi. Hasil terakhir: 89 passed.

## Hasil evaluasi

Evaluasi dijalankan oleh `pipelines/evaluate.py` dengan seed 42. Angka di bawah berasal dari `artifacts/evaluation.json`.

| Metrik MovieLens | ReelMatch | Baseline popularitas |
| --- | --- | --- |
| Presisi@10 | 5,12% | 3,79% |
| Recall@10 | 5,65% | 3,00% |
| nDCG@10 | 7,61% | 4,80% |
| Cakupan katalog | 31,94% | 1,34% |

Protokol: 607 pengguna, 6.948 film uji, 3.537 film katalog yang bisa dipetakan lewat TMDb ID. Untuk tiap pengguna, 20% film dengan rating minimal 4 disisihkan, sisanya menjadi profil. Film yang sudah pernah dinilai tidak masuk kandidat.

Kualitas intrinsik pada 200 film sampel: koherensi genre 84,1%, koherensi kata kunci 6,8%, keragaman daftar 74,0%, cakupan katalog 36,7%.

Perbandingan konfigurasi bobot dan alasan pemilihannya ada di [docs/model.md](docs/model.md).

## Tangkapan layar

| Beranda | Halaman film |
| --- | --- |
| ![Beranda](artifacts/screenshots/home-viewport.png) | ![Halaman film](artifacts/screenshots/movie-viewport.png) |

| Pencarian ambigu | Jelajah |
| --- | --- |
| ![Pencarian ambigu](artifacts/screenshots/search-ambiguous-viewport.png) | ![Jelajah](artifacts/screenshots/browse-viewport.png) |

![Beranda di ponsel](artifacts/screenshots/home-mobile-viewport.png)

Tangkapan layar ukuran penuh, termasuk halaman cara kerja, 404, dan versi mobile lain, ada di `artifacts/screenshots/`. Berkas `audit.json` mencatat status HTTP, jumlah gambar rusak, gambar tanpa alt, dan error konsol untuk setiap halaman.

## Dokumentasi

- [Dataset dan pipeline](docs/dataset.md)
- [Model dan evaluasi](docs/model.md)
- [Arsitektur](docs/architecture.md)
- [Alur algoritma](docs/algorithm.md)
- [Arah desain](docs/design.md)
- [API](docs/api.md)
- [Atribusi dan lisensi](docs/attribution.md)

## Batasan

- Katalog berhenti di awal 2017. Film sesudahnya tidak tersedia.
- Sinopsis berbahasa Inggris dan tidak diterjemahkan.
- Rekomendasi hanya menampilkan film dengan minimal 25 suara TMDb.
- Content-based filtering tidak membaca selera pengguna. Film awal yang sama menghasilkan daftar yang sama.
- Pencarian tidak mengoreksi salah eja yang jauh.

## Atribusi

This product uses the TMDb API but is not endorsed or certified by TMDb. Data film berasal dari TMDb melalui Kaggle. MovieLens dipakai hanya untuk evaluasi offline. Fraunces dan Karla memakai SIL Open Font License 1.1. Rincian ada di [docs/attribution.md](docs/attribution.md).
