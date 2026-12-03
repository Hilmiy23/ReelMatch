# Atribusi dan lisensi

Dokumen ini mencatat sumber data, gambar, font, dan batasan penggunaan.

## TMDb

ReelMatch memakai metadata film dan path poster dari TMDb. Teks atribusi yang ditampilkan di footer:

> This product uses the TMDb API but is not endorsed or certified by TMDb.

Poster dimuat langsung dari `https://image.tmdb.org/t/p/...`. Aplikasi hanya menyimpan `poster_path` dan TMDb ID, tidak menyimpan file gambar. Hak cipta poster tetap milik pemegang hak masing-masing dan TMDb. Poster dipakai untuk identifikasi film di antarmuka, bukan sebagai input algoritma.

Tidak ada API key di repository. Aplikasi tidak membutuhkan API key saat runtime karena tidak memanggil API TMDb untuk mencari data baru. Bila kelak ada integrasi yang membutuhkan key, key harus berada di environment variable dan tidak boleh dikirim ke frontend.

## Dataset TMDB 5000

Sumber utama: TMDB 5000 Movie Metadata yang dipublikasikan di Kaggle oleh TMDb.

- Halaman: https://www.kaggle.com/datasets/tmdb/tmdb-movie-metadata
- Isi yang dipakai: metadata film dan credits.
- Lisensi: data card Kaggle tidak menyatakan satu lisensi tunggal. Karena isinya metadata TMDb, ketentuan TMDb tetap berlaku. Proyek ini memakai data untuk keperluan akademik dan mencantumkan atribusi TMDb.
- Salinan yang diunduh berasal dari cermin GitHub publik dengan checksum yang dipatok di `pipelines/download_data.py`.

## The Movies Dataset

File `movies_metadata.csv` dari The Movies Dataset dipakai sebagai cadangan `poster_path` bila `poster_paths.csv` belum ada.

- Halaman: https://www.kaggle.com/datasets/rounakbanik/the-movies-dataset
- Isi yang dipakai: hanya kolom `id` dan `poster_path`.
- Dataset ini memuat metadata TMDb dan rating MovieLens. Ketentuan masing-masing sumber tetap berlaku.
- Pada praktiknya, cermin poster terkini menggantikan file ini karena banyak path lama sudah tidak valid.

## Cermin poster Hugging Face

`pipelines/fetch_posters.py` membaca `ada-datadruids/full_tmdb_movies_dataset` untuk menyegarkan path poster.

- Halaman: https://huggingface.co/datasets/ada-datadruids/full_tmdb_movies_dataset
- Data card mencantumkan ODC-By untuk metadata cermin. Gambar tetap disajikan oleh TMDb dan tunduk pada ketentuan TMDb.
- Yang diunduh hanya dua file parquet, bukan gambar. Setelah `poster_paths.csv` terbentuk, file parquet boleh dihapus.
- Checksum file dan hasil validasi 30 URL dicatat di `artifacts/poster_refresh.json`.

## MovieLens

MovieLens Latest Small dipakai hanya untuk evaluasi offline.

- Sumber: GroupLens Research, University of Minnesota.
- Halaman: https://grouplens.org/datasets/movielens/latest/
- Isi yang dipakai: `ratings.csv` dan `links.csv`.
- Data rating tidak ditampilkan ke pengguna, tidak dipakai untuk melatih model, dan tidak di-commit karena `data/raw/` diabaikan Git.
- Hasil evaluasi dipublikasikan sebagai angka agregat di `artifacts/evaluation.json` dan halaman "Cara kerja".

## Font

| Font | Berkas | Lisensi |
| --- | --- | --- |
| Fraunces | `static/fonts/fraunces-normal-latin.woff2`, `static/fonts/fraunces-italic-latin.woff2` | SIL Open Font License 1.1 |
| Karla | `static/fonts/karla-normal-latin.woff2` | SIL Open Font License 1.1 |

Salinan lisensi ada di `docs/OFL-Fraunces.txt` dan `docs/OFL-Karla.txt`. Font disajikan dari origin sendiri, bukan dari CDN pihak ketiga.

## Kode

Kode ditulis untuk UAS AI Kelompok 6. Tidak ada lisensi open source terpisah yang dicantumkan pada repository ini. Bila proyek akan dipublikasikan ulang, tambahkan lisensi yang disepakati kelompok dan pastikan ketentuan TMDb serta GroupLens tetap dipatuhi.

## Yang tidak disimpan

- File gambar poster.
- API key atau token.
- Data pengguna, cookie, atau analytics.
- Rating MovieLens di database aplikasi.

## Ringkasan kewajiban

1. Tampilkan atribusi TMDb di antarmuka. Sudah ada di footer dan halaman "Cara kerja".
2. Jangan mengklaim ReelMatch didukung atau disertifikasi TMDb.
3. Jangan menyimpan ulang poster secara massal.
4. Cantumkan sumber data dan font di dokumentasi.
5. Jangan mengekspos API key di frontend atau repository.
