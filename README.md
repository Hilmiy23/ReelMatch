# ReelMatch

ReelMatch membantu pengguna menemukan film yang mirip dengan satu film pilihan. Aplikasi membandingkan genre, kata kunci, pemain, sutradara, dan sinopsis dengan metode *content-based filtering*. Setiap rekomendasi menampilkan skor kemiripan, alasan pemilihan, dan kontribusi tiap fitur terhadap skor.

Katalog mencakup 4.767 film dari tahun 1916 hingga awal 2017. Pengguna dapat mencari film berdasarkan judul, judul asli, sutradara, atau pemain, serta menyaring katalog berdasarkan genre dan dekade. Untuk film dengan judul yang sama, hasil pencarian menampilkan tahun rilis dan nama sutradara.

![Beranda ReelMatch](artifacts/screenshots/home-viewport.png)

## Instalasi

Gunakan Python 3.13 dengan `pip` dan SQLite yang mendukung FTS5. Repositori sudah menyertakan basis data, model, dan hasil evaluasi. Jalankan perintah berikut dari direktori utama proyek.

### Menyiapkan lingkungan virtual

**Windows dengan PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux dan macOS**

```bash
python3.13 -m venv .venv
source .venv/bin/activate
```

### Menjalankan aplikasi

Setelah lingkungan virtual aktif, instal dependensi dan jalankan Flask.

```bash
python -m pip install -r requirements.txt
python -m flask run
```

Buka [ReelMatch](http://127.0.0.1:5000), cari *Before Sunrise* (1995), lalu pilih **Lihat komposisi skor** pada salah satu rekomendasi. Untuk *Before Sunset* (2004), genre dan sutradara memberi kontribusi terbesar pada skor kemiripan sebesar 66,1%.

Pencarian dan rekomendasi berjalan secara lokal. Peramban memuat poster dari TMDb melalui internet. Jika gambar tidak tersedia, aplikasi menampilkan inisial judul film.

### Konfigurasi

Untuk mengganti pengaturan bawaan, salin [`.env.example`](.env.example) menjadi `.env` atau atur variabel lingkungan berikut.

- `REELMATCH_DATABASE` menentukan lokasi basis data SQLite. Nilai bawaannya `data/processed/reelmatch.db`.
- `REELMATCH_MODEL_DIR` menentukan direktori model. Nilai bawaannya `data/processed/model`.
- `REELMATCH_ARTIFACTS_DIR` menentukan direktori statistik dan evaluasi. Nilai bawaannya `artifacts`.
- `REELMATCH_TMDB_IMAGE_BASE` menentukan alamat dasar poster. Nilai bawaannya `https://image.tmdb.org/t/p`.
- `FLASK_DEBUG` mengaktifkan mode debug jika bernilai `1`. Nilai bawaannya `0`.

## Metode rekomendasi

ReelMatch membentuk vektor TF-IDF terpisah untuk setiap fitur. Nama pemain dan istilah seperti `time_travel` dipertahankan sebagai satu token. Untuk sinopsis, model menggunakan kata tunggal dan pasangan kata berurutan setelah menyaring kata umum bahasa Inggris.

Setelah normalisasi L2, sistem menghitung *cosine similarity* antara film acuan dan setiap kandidat untuk masing-masing fitur. Skor akhir merupakan rata-rata berbobot dari kelima nilai kemiripan.

$$
S(q,c) = \frac{2G + 2K + 1{,}5P + D + O}{7{,}5}
$$

Dalam rumus ini, `G` mewakili genre, `K` kata kunci, `P` tiga pemain teratas, `D` sutradara, dan `O` sinopsis. Persentase yang tampil di halaman film menunjukkan tingkat kemiripan konten. Film acuan yang sama menghasilkan rekomendasi yang sama untuk setiap pengguna.

Halaman film menampilkan hingga delapan rekomendasi dengan skor minimal 0,05 dan sedikitnya 25 suara TMDb. Sistem mengecualikan film acuan dan mengurutkan kandidat berdasarkan skor tertinggi. Jika skornya sama, film dengan lebih banyak suara mendapat peringkat lebih tinggi.

Implementasi tersedia di [features.py](app/services/features.py) dan [recommender.py](app/services/recommender.py).

## Dataset dan pembangunan ulang model

[TMDB 5000 Movie Metadata](https://www.kaggle.com/datasets/tmdb/tmdb-movie-metadata) menyediakan metadata film, pemain, dan kru. Proses pengolahan menggabungkan data berdasarkan TMDb ID. Dari 4.803 film awal, 8 belum dirilis dan 28 tidak memiliki genre. Sebanyak 4.767 film masuk ke katalog akhir.

Untuk membangun ulang katalog, model, dan hasil evaluasi dari data mentah, jalankan perintah berikut secara berurutan. Proses ini akan mengganti berkas hasil pengolahan yang disertakan dalam repositori.

```bash
python pipelines/download_data.py
python pipelines/fetch_posters.py
python pipelines/build_dataset.py
python pipelines/train_model.py
python pipelines/evaluate.py
```

Langkah `fetch_posters.py` bersifat opsional. Skrip ini mengunduh sekitar 325 MB [metadata TMDb](https://huggingface.co/datasets/ada-datadruids/full_tmdb_movies_dataset) untuk memperbarui alamat poster. Jika `data/raw/poster_paths.csv` belum tersedia, `build_dataset.py` menggunakan `movies_metadata.csv` dengan cakupan poster yang lebih rendah.

## Evaluasi

### Relevansi berdasarkan rating pengguna

Evaluasi menggunakan [MovieLens Latest Small](https://grouplens.org/datasets/movielens/latest/) dari GroupLens. Sebanyak 3.537 film dapat dipetakan ke katalog melalui TMDb ID. Evaluasi mencakup 607 pengguna yang masing-masing memberi rating minimal 4 dari 5 pada setidaknya tiga film dalam katalog.

Untuk setiap pengguna, sistem memilih secara acak sekitar 20% film yang disukai sebagai data uji. Sisanya membentuk profil berupa rata-rata vektor per fitur. Proses ini menghasilkan 6.948 interaksi pengguna dengan film sebagai data uji. Film yang sudah dinilai di luar data uji dikeluarkan dari kandidat.

Evaluasi membandingkan sepuluh rekomendasi teratas untuk setiap profil dengan metode yang mengurutkan kandidat berdasarkan jumlah suara TMDb.

<table>
  <thead>
    <tr><th>Metrik</th><th>ReelMatch</th><th>Popularitas</th></tr>
  </thead>
  <tbody>
    <tr><td>Precision@10</td><td>5,12%</td><td>3,79%</td></tr>
    <tr><td>Recall@10</td><td>5,65%</td><td>3,00%</td></tr>
    <tr><td>Hit Rate@10</td><td>33,94%</td><td>19,60%</td></tr>
    <tr><td>nDCG@10</td><td>7,61%</td><td>4,80%</td></tr>
    <tr><td>Cakupan katalog</td><td>31,94%</td><td>1,34%</td></tr>
  </tbody>
</table>

Dari empat konfigurasi yang diuji, bobot setara menghasilkan Precision@10 tertinggi (6,13%). Bobot yang digunakan aplikasi menghasilkan cakupan terluas dengan 1.291 film unik dari 4.042 film yang memenuhi batas minimum jumlah suara.

### Kemiripan dan keragaman rekomendasi

Evaluasi pada 200 film acuan menghasilkan rata-rata kemiripan Jaccard sebesar 84,10% untuk genre dan 6,84% untuk kata kunci. Keragaman dalam daftar mencapai 73,96%. Sepuluh rekomendasi per film acuan mencakup 1.483 film unik atau 36,69% dari katalog yang memenuhi syarat.

[Skrip evaluasi](pipelines/evaluate.py) menggunakan seed 42. [Hasil lengkap](artifacts/evaluation.json) mencakup metrik setiap konfigurasi bobot.

## API

Semua endpoint berikut menggunakan metode `GET` dan mengembalikan JSON. Angka `76` pada contoh merupakan TMDb ID untuk *Before Sunrise*.

- `/api/cari?q=Batman` mencari film berdasarkan teks.
- `/api/saran?q=Bat` menampilkan saran judul.
- `/api/film/76` menampilkan metadata film.
- `/api/rekomendasi/76?limit=8` menampilkan rekomendasi, skor, alasan, dan kontribusi fitur.
- `/api/statistik` menampilkan statistik katalog, model, dan evaluasi.

## Pengujian

Jalankan pengujian dari direktori utama proyek dengan lingkungan virtual aktif.

```bash
python -m pytest -q
```

Pengujian mencakup ekstraksi fitur, perhitungan skor, pencarian SQLite, halaman aplikasi, API, penanganan poster, dan evaluasi.

## Struktur proyek

- [app/](app/) berisi aplikasi Flask, konfigurasi, akses SQLite, dan layanan rekomendasi berbasis scikit-learn, NumPy, dan SciPy.
- [pipelines/](pipelines/) berisi skrip pengunduhan, pengolahan data dengan pandas dan PyArrow, pelatihan model, serta evaluasi.
- [data/processed/](data/processed/) menyimpan katalog CSV, basis data SQLite, dan model TF-IDF.
- [templates/](templates/) dan [static/](static/) memuat templat Jinja, CSS, JavaScript, dan font.
- [tests/](tests/) berisi pengujian dengan pytest.
- [artifacts/](artifacts/) menyimpan statistik, hasil evaluasi, dan [tangkapan layar aplikasi](artifacts/screenshots/).

## Atribusi

Data film dan poster berasal dari [TMDb](https://www.themoviedb.org/). This product uses the TMDb API but is not endorsed or certified by TMDb.

Font [Fraunces](https://fonts.google.com/specimen/Fraunces) dan [Karla](https://fonts.google.com/specimen/Karla) menggunakan [SIL Open Font License 1.1](https://openfontlicense.org/open-font-license-official-text/).
