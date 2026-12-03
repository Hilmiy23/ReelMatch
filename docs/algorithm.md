# Alur algoritma

![Diagram alur algoritma](diagrams/algorithm-flow.svg)

Dokumen ini menelusuri satu permintaan rekomendasi dari pencarian sampai penjelasan, dengan rujukan ke kode yang benar-benar berjalan.

## 1. Masukan

Pengguna bisa masuk lewat tiga jalan:

- Mengetik judul di `/cari`.
- Membuka kartu film dari beranda, jelajah, atau hasil pencarian.
- Memanggil `/api/rekomendasi/<tmdb_id>`.

Semua jalan bermuara pada TMDb ID. Halaman film memakai route `movie_detail` di `app/routes.py:165`.

## 2. Pencarian

`search_movies` di `app/db.py:192` menjalankan tiga lapis pencarian:

1. **Judul persis.** `lower(title) = lower(?)` atau `lower(original_title) = lower(?)`. Hasil ini ditempatkan di `exact` dan selalu tampil paling atas.
2. **FTS5 dengan awalan kata.** `_fts_query` di `app/db.py:165` memecah kueri menjadi token, membuang token satu karakter kecuali angka, lalu membentuk `"token"*` yang digabung dengan `AND`. Pencarian memakai `bm25` dengan bobot judul 10, judul asli 6, sinopsis 1, sutradara 4, dan pemain 3.
3. **Fallback LIKE.** Bila FTS tidak menemukan apa pun, query mencocokkan sebagian judul, judul asli, sutradara, atau `cast_json`. Ini menangani salah ketik ringan dan nama yang tidak terpecah menjadi token FTS.

Hasil `exact` dikeluarkan dari `items` agar tidak tampil dua kali. `total` adalah jumlah kecocokan FTS, bukan jumlah item di halaman.

## 3. Ambiguitas dan film tidak ditemukan

Bila beberapa film punya judul persis sama, semuanya ditampilkan. Contohnya `Batman` memunculkan lebih dari satu film dengan tahun dan sutradara berbeda. Halaman menampilkan pemberitahuan `role="status"` agar pengguna memeriksa tahun sebelum membuka salah satunya. Tidak ada pemilihan otomatis berdasarkan popularitas.

Bila tidak ada hasil sama sekali, route mengembalikan 404 dengan halaman yang menjelaskan bahwa film tidak ada. Tidak ada rekomendasi yang dipaksakan dari judul yang salah.

Bila film ada tetapi tidak punya baris model, halaman tetap terbuka. Bagian rekomendasi menampilkan pesan bahwa model belum mencakup film tersebut.

## 4. Lookup baris

`Recommender.id_to_row` memetakan TMDb ID ke indeks baris. Pemetaan dibangun dari `movie_ids.json` saat model dimuat. Bila ID tidak ada, `recommend` mengembalikan daftar kosong tanpa error.

## 5. Skor lima bidang

`FeatureSpace.fit` di `app/services/features.py:183` membuat lima blok sparse:

| Blok | Dokumen | Dimensi |
| --- | --- | --- |
| `genres` | Token genre | 4.767 × 20 |
| `keywords` | Token kata kunci | 4.767 × 9.800 |
| `cast` | Tiga pemain teratas | 4.767 × 5.649 |
| `director` | Sutradara | 4.767 × 2.400 |
| `overview` | Sinopsis | 4.767 × 17.359 |

Setiap blok dinormalisasi L2. Untuk film kueri `q`, `Recommender.field_scores` di `app/services/recommender.py:81` menghitung:

```
cos_f(q, c) = q_f · c_f
```

Karena `q_f` dan `c_f` sudah L2, dot product sama dengan cosine. Hasilnya array sepanjang 4.767 untuk tiap bidang.

Blok dibuat terpisah, bukan digabung. Bila semua field digabung menjadi satu dokumen, bidang dengan token sedikit seperti genre bisa mendominasi cosine karena tokennya lebih padat. Dengan blok terpisah, bobot benar-benar menentukan pengaruh.

## 6. Penggabungan berbobot

`score_row` di `app/services/recommender.py:91` menjumlahkan:

```
S(q, c) = (2,0 × cos_genre + 2,0 × cos_keyword + 1,5 × cos_cast
           + 1,0 × cos_director + 1,0 × cos_overview) / 7,5
```

Karena penyebutnya jumlah bobot, skor berada di antara 0 dan 1. Kontribusi tiap bidang adalah `w_f × cos_f / 7,5`, dan jumlah semua kontribusi sama dengan skor.

## 7. Penyaringan dan pengurutan

`_ordered_candidates` di `app/services/recommender.py:107` memakai `np.lexsort` dengan kunci skor menurun, lalu `vote_count` menurun untuk memecah seri. Film kueri sendiri dibuang.

Aturan kandidat:

- Skor minimal 0,05. Di bawah itu, kemiripan dianggap terlalu lemah untuk ditampilkan.
- Minimal 25 suara TMDb. Film tanpa cukup suara tidak cukup terverifikasi untuk direkomendasikan.
- Maksimal 20 hasil lewat API, 8 di halaman film.

Katalog memiliki 4.042 film yang memenuhi ambang suara. Film lain tetap bisa dicari dan dibuka, hanya tidak muncul sebagai rekomendasi.

## 8. Penjelasan

`Recommender.explain` di `app/services/recommender.py:174` menghitung:

- Irisan genre, maksimal tiga.
- Irisan kata kunci, maksimal tiga.
- Irisan tiga pemain teratas.
- Sutradara yang sama.
- Cosine sinopsis minimal 0,12.

Alasan disusun sebagai kalimat pendek, diurutkan berdasarkan kontribusi bidang, lalu diambil tiga teratas. Bila tidak ada irisan istilah, dipakai kalimat umum bahwa kemiripan berasal dari gabungan sinopsis dan tema. Ini lebih jujur daripada memaksakan alasan yang tidak ada.

## Pseudocode

```
function recommend(tmdb_id, limit):
    row = id_to_row[tmdb_id]
    if row is missing: return []

    scores = zeros(N)
    for field in five_fields:
        q = block[field].row(row)
        if q has no non-zero: continue
        scores += weight[field] * (q @ block[field].T)
    scores /= 7.5

    order = lexsort(desc vote_count, desc scores)
    results = []
    for candidate in order:
        if candidate == row: continue
        if scores[candidate] < 0.05: break
        if vote_count[candidate] < 25: continue
        results.append(candidate with explain(...))
        if len(results) == limit: break
    return results
```

## Contoh jejak

Kueri: Before Sunrise (TMDb 76).

| Bidang | Cosine | Bobot | Kontribusi |
| --- | --- | --- | --- |
| Genre | 1,000 | 2,0 | 0,2667 |
| Kata kunci | 0,443 | 2,0 | 0,1181 |
| Pemain | 0,573 | 1,5 | 0,1145 |
| Sutradara | 1,000 | 1,0 | 0,1333 |
| Sinopsis | 0,215 | 1,0 | 0,0287 |
| **Total** | | **7,5** | **0,6612** |

Hasil teratas: Before Sunset (2004) dengan skor 0,6612 atau 66,1%. Alasan yang tampil: genre Drama dan Romance, sutradara Richard Linklater, serta kata kunci dialogue, talking, dan soulmates.

Angka cosine di tabel adalah nilai yang dilaporkan `pair_field_cosine`, dibulatkan. Kontribusi dijumlahkan dari nilai penuh, sehingga bisa berbeda sedikit dari perkalian angka bulat di tabel.

## Kasus tepi

| Kasus | Perilaku |
| --- | --- |
| Judul tidak ada | 404 |
| Lebih dari satu judul persis | Semua ditampilkan, pengguna memilih |
| Film tanpa baris model | Halaman terbuka, rekomendasi kosong |
| Bidang tanpa token | Kontribusi bidang 0, tidak error |
| Kueri satu karakter | FTS dilewati, fallback LIKE |
| Katalog terlalu kecil untuk `min_df` | Blok kosong, model tetap jalan |
| Model belum dilatih | Endpoint rekomendasi 503 |
| Poster gagal dimuat | Fallback inisial |

## Kompleksitas

Untuk satu kueri:

- Lima perkalian matriks-vektor sparse. Total non-zero kelima blok 202.224, jadi biayanya proporsional terhadap angka itu.
- Pengurutan 4.767 skor, `O(N log N)`.
- Penjelasan hanya dihitung untuk kandidat yang lolos, bukan seluruh katalog.

Memori model sekitar 1 MB terkompresi, jauh lebih kecil dari matriks padat 4.767 × 4.767. Pelatihan penuh tercatat 0,71 detik pada mesin pengembangan.

## Mengapa bukan satu TF-IDF gabungan

Satu dokumen gabungan akan mencampur istilah genre, nama pemain, dan kata sinopsis dalam satu ruang. Panjang dokumen dan kepadatan istilah berbeda antar bidang, sehingga cosine didominasi bidang yang tokennya paling padat. Memisahkan blok membuat setiap bidang punya ruang sendiri, dan rata-rata berbobot memberi kendali yang bisa diuji. Perbandingan bobot di `docs/model.md` menunjukkan bahwa kendali ini mengubah hasil secara terukur.
