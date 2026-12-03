# Arsitektur

![Diagram arsitektur](diagrams/architecture.svg)

ReelMatch memisahkan pekerjaan offline dan runtime. Pipeline offline menghasilkan empat artefak: CSV bersih, SQLite, model TF-IDF, dan JSON statistik. Aplikasi Flask hanya membaca artefak itu, sehingga permintaan pengguna tidak pernah menjalankan pelatihan atau menulis ke database.

## Komponen

| Komponen | Berkas | Tanggung jawab |
| --- | --- | --- |
| Pengunduh data | `pipelines/download_data.py` | Unduh sumber dengan checksum, ekstrak MovieLens |
| Penyegar poster | `pipelines/fetch_posters.py` | Pindai cermin parquet, tulis `poster_paths.csv`, validasi URL |
| Pembangun katalog | `pipelines/build_dataset.py` | Bersihkan data, tulis CSV dan SQLite, catat statistik |
| Pelatih model | `pipelines/train_model.py` | Latih lima blok TF-IDF, simpan artefak dan contoh |
| Evaluator | `pipelines/evaluate.py` | Metrik intrinsik, MovieLens, perbandingan bobot |
| App factory | `app/__init__.py` | Muat konfigurasi, model, statistik, filter Jinja, header keamanan |
| Route | `app/routes.py` | Halaman HTML dan lima endpoint JSON |
| Akses data | `app/db.py` | Koneksi per request, FTS5, filter, rail, saran judul |
| Fitur | `app/services/features.py` | Normalisasi istilah, vectorizer, blok sparse |
| Rekomendasi | `app/services/recommender.py` | Skor cosine berbobot, top-N, penjelasan |
| Tampilan | `templates/`, `static/` | Jinja, CSS, JavaScript, font lokal |

## Alur runtime

Saat `create_app()` dipanggil:

1. Konfigurasi dibaca dari environment dan `.env`.
2. `dataset_stats.json`, `model_stats.json`, dan `evaluation.json` dimuat bila ada.
3. Bila database dan `feature_space.json` tersedia, seluruh baris film dimuat dan `Recommender` dibangun sekali. Objek disimpan di `app.extensions["recommender"]`.
4. Filter Jinja untuk format angka, persen, URL poster, `srcset`, dan inisial didaftarkan.
5. Blueprint route dan handler 404/500 dipasang.
6. Setiap respons mendapat header CSP, `X-Content-Type-Options`, `Referrer-Policy`, dan `X-Frame-Options`.

Bila database atau model belum ada, aplikasi tetap bisa start. Halaman katalog menampilkan data seadanya, dan endpoint rekomendasi mengembalikan 503. Ini memudahkan pengembangan sebelum pipeline dijalankan.

## Permintaan halaman film

```
Browser GET /film/76
  -> routes.movie_detail(76)
  -> db.get_movie(76)                     satu baris SQLite
  -> recommender.recommend(76, limit=8)   skor lima blok, saring, urutkan
  -> recommender.explain(...)             irisan istilah dan kontribusi
  -> render movie.html                    poster, alasan, skor
```

`db.get_movie` memakai koneksi SQLite milik request. Koneksi ditutup otomatis oleh `teardown_appcontext`. Mode `query_only` mencegah route menulis tanpa sengaja.

## Penyimpanan

| Artefak | Ukuran | Dibaca oleh |
| --- | --- | --- |
| `reelmatch.db` | 9.375.744 byte | Setiap halaman dan API |
| `block_*.npz` | total sekitar 1,02 MB | Runtime rekomendasi |
| `vectorizers.joblib` | 389.041 byte | Hanya saat evaluasi atau pelatihan ulang |
| `movie_ids.json` | 46.449 byte | Pemetaan TMDb ID ke baris |
| `dataset_stats.json` | beberapa KB | Beranda, tentang, API statistik |
| `model_stats.json` | beberapa KB | Tentang, API statistik |
| `evaluation.json` | beberapa KB | Tentang, API statistik |

Model disimpan terpisah dari kode dan data mentah. Mengganti model cukup menimpa folder `data/processed/model/`, tanpa mengubah route.

## Poster

Poster tidak melewati server. Template menghasilkan URL `https://image.tmdb.org/t/p/<ukuran><path>` dan browser memuatnya langsung. `srcset` menyediakan `w185`, `w342`, dan `w500`; `sizes` menyesuaikan lebar kartu. Gambar di bawah lipatan memakai `loading="lazy"` dan `decoding="async"`. Poster utama memakai `fetchpriority="high"`.

Bila `poster_path` kosong, template merender blok inisial dengan `role="img"` dan label aksesibel. Bila gambar gagal dimuat, JavaScript menambahkan kelas yang menyembunyikan elemen gambar dan menampilkan fallback.

## Keamanan

- CSP: `default-src 'self'`, `img-src 'self' <origin gambar> data:`, `style-src 'self'`, `script-src 'self'`, `font-src 'self'`, `connect-src 'self'`, `frame-ancestors 'none'`.
- Tidak ada inline script atau style. JavaScript eksternal dimuat dengan `defer`.
- Tidak ada API key di HTML, JavaScript, atau repository.
- Input pencarian di-escape oleh Jinja dan dipakai sebagai parameter SQL, bukan disisipkan ke string.
- Path poster divalidasi harus diawali `/` dan tidak boleh mengandung `..`.
- `MAX_CONTENT_LENGTH` dibatasi 64 KB.

## Catatan penerapan

Server pengembangan Flask cukup untuk demonstrasi. Untuk produksi, jalankan di belakang WSGI seperti Waitress atau Gunicorn, aktifkan HTTPS, dan tambahkan rate limit di reverse proxy. SQLite cocok untuk katalog sebesar ini karena beban baca didominasi pencarian FTS dan satu koneksi per request.
