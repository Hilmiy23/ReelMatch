# Dataset dan pipeline

Dokumen ini menjelaskan pemilihan dataset, aturan pembersihan, sumber poster, dan cara mereproduksi seluruh artefak.

## Perbandingan kandidat

| Kandidat | Sinopsis | Genre | Kata kunci | Pemain dan kru | TMDb ID | Ukuran | Keputusan |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TMDB 5000 Movie Metadata | Ada | Ada | Ada | Ada di file credits | Ada | 4.803 film | Dipakai sebagai sumber utama |
| The Movies Dataset (45.000 film) | Ada | Ada | Di file terpisah | Di file terpisah | Ada | 45.000 film | Hanya metadata poster yang dipakai |
| MovieLens Latest Small | Tidak ada | Genre bergaya MovieLens | Tag pengguna | Tidak ada | Lewat `links.csv` | 9.742 film, 100.836 rating | Hanya untuk evaluasi offline |

TMDB 5000 dipilih karena satu file metadata dan satu file credits sudah memuat semua fitur yang dibutuhkan model: sinopsis, genre, kata kunci, tiga nama pemain teratas, dan sutradara. Kunci `id` juga langsung berupa TMDb ID, sehingga metadata dan poster bisa dicocokkan tanpa menebak lewat judul.

The Movies Dataset berisi lebih banyak film, tetapi salinan yang tersedia untuk proyek ini hanya menyertakan `movies_metadata.csv`. Tanpa file kata kunci dan kredit tambahan, dataset itu tidak bisa menyuplai fitur teks yang lengkap. Karena itu file tersebut hanya dipakai sebagai cadangan `poster_path`.

MovieLens tidak punya sinopsis, kata kunci, atau pemain, jadi tidak bisa menjadi sumber fitur content-based. Dataset ini tetap berguna karena rating pengguna memberi sinyal relevansi eksternal untuk evaluasi.

## Sumber dan checksum

Semua sumber diunduh oleh `pipelines/download_data.py` dengan URL dan SHA-256 yang dipatok. Bila file sudah ada dan checksum cocok, unduhan dilewati.

| File | Sumber | SHA-256 |
| --- | --- | --- |
| `tmdb_5000_movies.csv` | Cermin GitHub dari rilis Kaggle TMDB 5000 | `1e0584a8dd374120e4ed4f2b81f0d2bd0eb95a554708e4a350d00ed5c46d2825` |
| `tmdb_5000_credits.csv` | Cermin GitHub dari rilis Kaggle TMDB 5000 | `9d0050599ff88d40366c4841204b1489862bca346bfa46c20b05a65d14508435` |
| `movies_metadata.csv` | Cermin GitHub The Movies Dataset | `11e3bf6e475960fc96737b1c5d7598087f87a720e7388d9bff9b19294622b92e` |
| `ml-latest-small.zip` | GroupLens Research | `696d65a3dfceac7c45750ad32df2c259311949efec81f0f144fdfb91ebc9e436` |
| `poster_paths.csv` | Hasil `fetch_posters.py` | `e2fdfc4c2ec6f58ab5cb031702810c5d6b010c93bb6f49b39f139bebaf2e0f44` |

Checksum sumber juga dicatat ulang di `artifacts/dataset_stats.json` pada kunci `source_sha256`.

## Urutan pipeline

```powershell
.\.venv\Scripts\python.exe pipelines\download_data.py
.\.venv\Scripts\python.exe pipelines\fetch_posters.py
.\.venv\Scripts\python.exe pipelines\build_dataset.py
.\.venv\Scripts\python.exe pipelines\train_model.py
.\.venv\Scripts\python.exe pipelines\evaluate.py
```

| Tahap | Masukan | Keluaran |
| --- | --- | --- |
| `download_data.py` | URL publik | `data/raw/*.csv`, `data/raw/ml-latest-small/` |
| `fetch_posters.py` | `tmdb_5000_movies.csv`, cermin parquet | `data/raw/poster_paths.csv`, `artifacts/poster_refresh.json` |
| `build_dataset.py` | Empat sumber di atas | `data/processed/movies_clean.csv`, `data/processed/reelmatch.db`, `artifacts/dataset_stats.json` |
| `train_model.py` | SQLite dan CSV bersih | `data/processed/model/*`, `artifacts/model_stats.json` |
| `evaluate.py` | SQLite, model, MovieLens | `artifacts/evaluation.json` |

`fetch_posters.py` sengaja dijalankan sebelum `build_dataset.py` karena membaca daftar ID dari file mentah, bukan dari database. Dengan begitu pipeline bisa dijalankan dari nol tanpa ketergantungan urutan yang tersembunyi.

## Aturan pembersihan

`build_dataset.py` memakai TMDb ID sebagai kunci utama. Judul tidak pernah dipakai untuk menggabungkan tabel.

1. Metadata film digabung dengan credits lewat `id` dan `movie_id` dengan validasi satu ke satu.
2. Baris tanpa TMDb ID atau judul dibuang.
3. Film dengan status selain `Released` dibuang.
4. Film tanpa genre dibuang karena genre adalah penanda paling stabil di katalog.
5. Film tanpa satu pun fitur teks dibuang.
6. ID ganda dibuang, hanya kemunculan pertama yang dipakai.
7. Tahun diambil dari `release_date`, runtime nol dianggap tidak diketahui, dan rating tanpa suara dianggap kosong.
8. Teks dinormalisasi spasinya. Daftar genre, kata kunci, pemain, dan negara disimpan sebagai JSON di SQLite.
9. `title_sort` membuang artikel awal seperti The, A, An, El, La, Le, dan Los agar urutan judul masuk akal.

Hasil penyaringan:

| Tahap | Jumlah |
| --- | --- |
| Baris mentah | 4.803 |
| Dibuang karena belum rilis | 8 |
| Dibuang karena tanpa genre | 28 |
| Dibuang karena tanpa fitur | 0 |
| ID ganda | 0 |
| **Film dipakai** | **4.767** |

## Statistik katalog

| Ukuran | Nilai |
| --- | --- |
| Rentang tahun | 1916 sampai 2017 |
| Genre | 20 |
| Bahasa asli | 37 |
| Median runtime | 104 menit |
| Median panjang sinopsis | 48 kata |
| Cakupan sinopsis | 99,94% |
| Cakupan sutradara | 99,71% |
| Cakupan pemain | 99,48% |
| Cakupan kata kunci | 91,97% |
| Cakupan poster | 99,48% (4.742 dari 4.767) |
| Ukuran SQLite | 9.375.744 byte |

Sebaran dekade: 2000-an 2.037 film, 2010-an 1.425, 1990-an 776, 1980-an 277, 1970-an 109, dan sisanya sebelum 1970.

Genre terbanyak: Drama 2.292, Comedy 1.718, Thriller 1.272, Action 1.153, Romance 893. Genre paling sedikit: TV Movie 8, Foreign 34, Western 82.

Film tanpa poster tetap masuk katalog dan memakai fallback inisial. Contoh: `/film/183894` (Emma, 2009).

## Poster

Masalah utama data 2017 adalah banyak `poster_path` sudah tidak valid di `image.tmdb.org`. Untuk memperbaikinya, `fetch_posters.py` membaca cermin metadata TMDb terkini di Hugging Face (`ada-datadruids/full_tmdb_movies_dataset`), memindai 1.142.342 baris, dan mengambil dua kolom saja: `id` dan `poster_path`.

Hasilnya:

- 4.803 ID katalog diperiksa.
- 4.772 poster cocok, 4.742 di antaranya masuk katalog akhir.
- 25 film tanpa poster memakai fallback.
- 30 dari 30 URL sampel mengembalikan HTTP 200.
- Tidak ada file gambar yang diunduh. Aplikasi menyimpan path dan memuat gambar langsung dari CDN TMDb.

Cermin TMDb meninggalkan beberapa judul tanpa poster. Untuk kasus yang punya padanan jelas, `data/raw/poster_overrides.csv` menyimpan perbaikan manual (`tmdb_id,poster_path`). `fetch_posters.py` memvalidasi path dan menerapkan override setelah pemindaian, jadi hasilnya tetap ada saat pipeline dijalankan ulang. Contoh saat ini: `333355` (Star Wars: Clone Wars: Volume 1) memakai poster dari entri TMDb ganda `1390592` untuk Volume One.

Validasi sampel bisa diulang:

```powershell
.\.venv\Scripts\python.exe pipelines\fetch_posters.py --validate 30
```

Bukti lengkap ada di `artifacts/poster_refresh.json`, termasuk checksum file parquet dan hash `poster_paths.csv`.

## Skema keluaran

`data/processed/movies_clean.csv` memuat kolom:

```
tmdb_id, imdb_id, title, original_title, title_sort, year, release_date,
runtime, overview, tagline, poster_path, vote_average, vote_count,
popularity, original_language, director, cast, genres, keywords, countries
```

Tabel SQLite:

| Objek | Isi |
| --- | --- |
| `movies` | Satu baris per film, termasuk JSON untuk cast, genres, keywords, countries |
| `movie_genres` | Relasi film dan genre, dipakai filter |
| `movie_keywords` | Relasi film dan kata kunci |
| `movies_fts` | FTS5 external-content dengan `rowid = tmdb_id` |
| `meta` | Versi dataset, jumlah film, cakupan poster, hash CSV bersih |

`movies.model_row` diisi oleh `train_model.py` agar halaman film tahu baris model mana yang harus dipakai.

## Reproduksibilitas

- Semua unduhan dipatok dengan checksum.
- Pemilihan sampel evaluasi memakai seed 42.
- Statistik dan hasil evaluasi ditulis sebagai JSON, bukan angka yang ditempel manual di template.
- `build_dataset.py` menulis hash CSV bersih ke `meta` dan `artifacts/model_stats.json`, sehingga model bisa dicek terhadap data yang melatihnya.
- Perintah pipeline tidak memerlukan API key.

## Keterbatasan data

- Katalog berhenti di awal 2017. Film setelahnya, termasuk banyak film independen, tidak ada.
- Cermin Kaggle tidak memuat beberapa judul akhir 2016, misalnya Arrival, La La Land, Moonlight, In the Mood for Love, dan Parasite. Film demo karena itu dipilih dari katalog yang benar-benar ada.
- 383 film tidak punya kata kunci, sehingga model hanya memakai genre, pemain, sutradara, dan sinopsis untuk film tersebut.
- Sinopsis berbahasa Inggris dan tidak diterjemahkan.
- 23 film tidak punya runtime dan 3 film tidak punya sinopsis. Kolom itu dibiarkan kosong, bukan diisi tebakan.
