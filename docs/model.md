# Model dan evaluasi

ReelMatch memakai content-based filtering. Setiap film diubah menjadi lima vektor TF-IDF, satu vektor per bidang. Kemiripan dua film adalah rata-rata berbobot dari cosine similarity kelima bidang tersebut.

## Definisi masalah

Diberikan film kueri `q`, urutkan kandidat `c` dari katalog berdasarkan skor:

```
S(q, c) = Σ_f (w_f × cos_f(q, c)) / Σ_f w_f
```

`cos_f` adalah cosine similarity di ruang TF-IDF bidang `f`. Karena penyebutnya jumlah bobot, skor selalu berada di antara 0 dan 1. Nilai itu bukan probabilitas dan bukan penilaian kualitas film.

## Bidang fitur

| Bidang | Isi | Bobot | Kosakata | Non-zero |
| --- | --- | --- | --- | --- |
| `genres` | Daftar genre TMDb | 2,0 | 20 | 12.144 |
| `keywords` | Kata kunci TMDb | 2,0 | 9.800 | 36.152 |
| `cast` | Tiga pemain teratas | 1,5 | 5.649 | 14.197 |
| `director` | Sutradara | 1,0 | 2.400 | 4.767 |
| `overview` | Sinopsis resmi | 1,0 | 17.359 | 134.964 |

Total bobot 7,5. Angka kosakata dan non-zero berasal dari `artifacts/model_stats.json` setelah model dilatih pada 4.767 film.

Setiap bidang punya ruang TF-IDF sendiri. Ini keputusan penting. Bila semua bidang digabung menjadi satu dokumen lalu dihitung satu cosine, bidang dengan sedikit token seperti genre bisa mendominasi karena tokennya lebih padat. Dengan ruang terpisah dan rata-rata berbobot, pengaruh tiap bidang sesuai bobot yang dideklarasikan.

## Preprocessing

Nama genre, kata kunci, pemain, dan sutradara diubah menjadi satu token per istilah:

- Unicode dinormalisasi NFKD dan karakter non-ASCII dibuang bila memungkinkan.
- Teks dihurufkan kecil, spasi dan tanda baca diganti garis bawah.
- Istilah majemuk tetap satu token, misalnya `science_fiction` atau `time_travel`.
- Pemain dibatasi tiga nama teratas.
- Sinopsis memakai teks asli, bukan daftar token.

Konfigurasi vectorizer:

| Bidang | Konfigurasi |
| --- | --- |
| Kategorikal | `lowercase=False`, token `\w[\w_]*`, `sublinear_tf=True`, `norm="l2"` |
| Sinopsis | `lowercase=True`, stopword Inggris, n-gram 1 sampai 2, `min_df=2`, `max_df=0.90`, `max_features=30000`, `sublinear_tf=True`, `strip_accents="unicode"`, `norm="l2"` |

Setelah transformasi, setiap baris dinormalisasi L2 ulang agar cosine sama dengan dot product. Model disimpan sebagai matriks sparse per bidang (`block_*.npz`), daftar ID (`movie_ids.json`), dan metadata bobot (`feature_space.json`).

## Pembobotan dan dasar pemilihan

Bobot tidak dipilih hanya dari intuisi. Empat konfigurasi diuji pada pengguna dan data uji MovieLens yang sama, lalu dibandingkan pada relevansi, koherensi genre, keragaman, dan cakupan.

| Konfigurasi | Presisi@10 | Recall@10 | nDCG@10 | Koherensi genre | Keragaman | Cakupan |
| --- | --- | --- | --- | --- | --- | --- |
| **Bobot aplikasi** | **5,12%** | **5,65%** | **7,61%** | **84,1%** | **74,0%** | **31,94%** |
| Genre dominan | 1,76% | 2,42% | 2,76% | 93,4% | 30,9% | 31,89% |
| Tanpa pemain | 3,84% | 4,11% | 5,60% | 82,3% | 70,4% | 30,95% |
| Bobot setara | 6,13% | 6,43% | 8,71% | 75,4% | 80,8% | 28,55% |

Bobot aplikasi: genre 2,0, kata kunci 2,0, pemain 1,5, sutradara 1,0, sinopsis 1,0.

Pembacaan hasil:

- Genre dominan menghasilkan daftar paling seragam secara genre, tetapi presisi jatuh ke 1,76% dan keragaman hanya 30,9%. Daftar seperti ini hampir selalu berisi film bergenre sama tanpa variasi tema.
- Tanpa pemain menurunkan presisi dan koherensi genre. Pemain ternyata membawa sinyal yang berguna, bukan hanya noise.
- Bobot setara menang tipis pada presisi dan nDCG, tetapi kehilangan 8,7 poin koherensi genre dan 3,4 poin cakupan. Daftarnya lebih longgar secara tema dan menjangkau katalog lebih sempit.
- Bobot aplikasi dipilih sebagai kompromi: genre dan kata kunci sama-sama 2,0 agar tema terbaca, pemain 1,5 agar wajah yang berulang tetap berpengaruh, dan sinopsis 1,0 karena bahasanya kaya tetapi paling berisik.

Tidak ada konfigurasi yang menang di semua metrik. Bobot setara tetap lebih tinggi pada presisi. Pemilihan ini memprioritaskan daftar yang koheren secara genre dan cukup beragam, bukan presisi tertinggi saja.

## Alur peringkat

Untuk film kueri `q`:

1. Cari baris model `q` di `movie_ids.json`. Bila tidak ada, kembalikan daftar kosong.
2. Untuk setiap bidang, ambil vektor baris `q` lalu hitung dot product dengan seluruh matriks bidang. Karena vektor sudah L2, hasilnya cosine.
3. Jumlahkan `w_f × cos_f`, lalu bagi dengan 7,5.
4. Urutkan menurun berdasarkan skor. `vote_count` hanya memecah seri yang benar-benar sama.
5. Buang film kueri sendiri.
6. Hentikan saat skor di bawah 0,05.
7. Lewati kandidat dengan suara TMDb di bawah 25.
8. Ambil N teratas, lalu hitung penjelasan.

Pseudocode:

```
scores = zeros(N)
for field in [genres, keywords, cast, director, overview]:
    q = block[field].row(row)
    scores += weight[field] * (q @ block[field].T)
scores /= 7.5

order = lexsort(desc vote_count, desc scores)
for candidate in order:
    if candidate == row: continue
    if scores[candidate] < 0.05: break
    if vote_count[candidate] < 25: continue
    emit candidate
    stop after N
```

Biaya satu kueri adalah lima perkalian matriks-vektor sparse ditambah pengurutan. Total non-zero kelima blok hanya 202.224 untuk 4.767 film, jadi seluruh skor bisa dihitung dalam milidetik di mesin biasa. Pelatihan model tercatat 0,71 detik.

## Penjelasan rekomendasi

Untuk setiap kandidat, `Recommender.explain` menghitung:

- Genre yang sama, maksimal tiga.
- Kata kunci yang sama, maksimal tiga.
- Pemain yang sama dari tiga nama teratas.
- Sutradara yang sama.
- Cosine sinopsis minimal 0,12, yang berarti tema teksnya berdekatan.

Alasan diurutkan berdasarkan kontribusi bidang, lalu diambil tiga teratas. Kontribusi tiap bidang adalah:

```
kontribusi_f = w_f × cos_f / 7,5
```

Persentase ini yang ditampilkan di halaman film. Contohnya, Before Sunrise ke Before Sunset mendapat skor 0,661 dengan alasan genre Drama dan Romance, sutradara Richard Linklater, serta kata kunci dialogue, talking, dan soulmates.

## Evaluasi intrinsik

Sampel 200 film diambil dari katalog dengan minimal 25 suara, seed 42. Untuk setiap film, sepuluh rekomendasi teratas dihitung, lalu:

- **Koherensi genre**: rata-rata Jaccard genre antara film kueri dan tiap rekomendasi.
- **Koherensi kata kunci**: rata-rata Jaccard kata kunci.
- **Keragaman**: satu dikurangi rata-rata cosine berbobot antar rekomendasi dalam satu daftar.
- **Cakupan**: bagian katalog yang muncul di sedikitnya satu daftar.

Hasil:

| Metrik | Nilai |
| --- | --- |
| Film sampel | 200 |
| Daftar kosong | 0 |
| Panjang daftar rata-rata | 10,0 |
| Koherensi genre | 84,1% |
| Koherensi kata kunci | 6,8% |
| Keragaman | 74,0% |
| Cakupan katalog | 36,7% (1.483 film dari 4.042) |

Koherensi kata kunci rendah karena kata kunci TMDb sangat spesifik dan jarang berulang. Angka ini dilaporkan apa adanya, bukan disembunyikan.

## Evaluasi MovieLens

MovieLens Latest Small dipetakan ke katalog lewat `links.csv` dan TMDb ID. Hanya film yang ada di katalog dan punya minimal 25 suara yang masuk kandidat.

Protokol:

1. Ambil pengguna yang punya minimal tiga film dengan rating minimal 4 dan bisa dipetakan.
2. Urutkan film yang disukai, kocok dengan seed 42, lalu sisihkan 20% sebagai data uji. Sisanya menjadi profil.
3. Profil diubah menjadi vektor rata-rata per bidang, lalu dinormalisasi L2.
4. Peringkatkan kandidat dengan rumus yang sama seperti aplikasi. Film yang sudah pernah dinilai pengguna dikeluarkan dari kandidat.
5. Hitung Presisi@10, Recall@10, hit rate, nDCG@10, dan cakupan.
6. Bandingkan dengan baseline popularitas yang mengurutkan kandidat menurut jumlah suara TMDb.

Hasil:

| Metrik | ReelMatch | Baseline popularitas |
| --- | --- | --- |
| Pengguna | 607 | 607 |
| Film uji | 6.948 | 6.948 |
| Presisi@10 | 5,12% | 3,79% |
| Recall@10 | 5,65% | 3,00% |
| Hit rate@10 | 33,94% | 19,60% |
| nDCG@10 | 7,61% | 4,80% |
| Cakupan katalog | 31,94% | 1,34% |

ReelMatch mengungguli baseline popularitas pada semua metrik relevansi. Baseline hanya menjangkau 54 film berbeda, sedangkan ReelMatch menjangkau 1.291 film.

Evaluasi ini punya batas. Hanya 3.537 film katalog yang bisa dipetakan ke MovieLens, jadi hasilnya tidak mewakili seluruh 4.767 film. Rating MovieLens juga berasal dari selera pengguna nyata, sementara ReelMatch tidak memakai data pengguna saat melayani rekomendasi. Angka ini mengukur kecocokan tidak langsung, bukan akurasi personalisasi.

## Judul ambigu dan film tidak ditemukan

- Pencarian lebih dulu mencocokkan judul atau judul asli secara persis. Semua hasil persis ditampilkan di atas hasil lain, lengkap dengan tahun dan sutradara.
- Bila ada lebih dari satu judul persis sama, halaman menampilkan pemberitahuan agar pengguna memeriksa tahun dan sutradara. Tidak ada pemilihan otomatis.
- Bila tidak ada hasil persis, pencarian memakai FTS5 dengan awalan kata. Bila tetap kosong, fallback `LIKE` mencocokkan sebagian judul, sutradara, atau pemain.
- Film yang tidak ada mengembalikan 404 dengan halaman yang menjelaskan situasinya.
- Film yang ada di katalog tetapi tidak punya baris model tetap bisa dibuka. Halaman menampilkan pesan bahwa rekomendasi belum tersedia.

## Keterbatasan model

- TF-IDF mencocokkan istilah, bukan makna. Sinonim dan konsep yang ditulis berbeda tidak otomatis terhubung.
- Kata kunci jarang berulang, sehingga kontribusinya pada penjelasan sering kecil meskipun bobotnya 2,0.
- Sinopsis berbahasa Inggris, sedangkan antarmuka berbahasa Indonesia.
- Ambang 25 suara TMDb membuat film sangat jarang tidak pernah muncul sebagai rekomendasi.
- Tidak ada personalisasi. Dua pengguna dengan film awal yang sama mendapat daftar yang sama.
- Katalog berhenti di awal 2017.

## Melatih ulang

```powershell
.\.venv\Scripts\python.exe pipelines\train_model.py
.\.venv\Scripts\python.exe pipelines\evaluate.py
```

`train_model.py` menulis ulang `data/processed/model/` dan `artifacts/model_stats.json`. `evaluate.py` menulis `artifacts/evaluation.json`. Halaman "Cara kerja" membaca kedua artefak itu, jadi angka di situs selalu berasal dari hasil yang benar-benar dihitung.
