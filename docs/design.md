# Arah desain

ReelMatch dibaca sebagai katalog film editorial untuk penonton yang sudah punya satu film pijakan, dengan bahasa visual program bioskop cetak. Dial yang dipakai: **ENERGY 2 / RHYTHM 3 / MOTION 1**.

## Keputusan dan alasannya

| Keputusan | Alasan satu baris |
| --- | --- |
| Palet kertas, tinta, dan bata | Meniru program bioskop cetak, dengan bata sebagai satu aksen untuk tautan dan skor. |
| Fraunces untuk judul, Karla untuk teks | Fraunces memberi karakter editorial pada judul film, Karla tetap terbaca di ukuran kecil dan label. |
| Tema terang tetap, tanpa toggle | Metafora kertas cetak adalah identitas produk; mode gelap akan mematahkannya dan tidak ada kebutuhan pengguna yang menuntutnya. |
| Hero dua kolom dengan satu poster besar | Poster adalah isi utama, bukan dekorasi, dan satu poster memberi titik fokus yang jelas per layar. |
| Rak genre, indeks genre, dan tabel | Tiga komposisi berbeda membuat irama halaman tidak seragam. |
| Garis tipis, bidang warna, tanpa bayangan besar | Hirarki dibangun dari ukuran, berat, dan warna, bukan dari elemen yang melayang. |
| Radius 0 | Sudut tegak mengikuti karakter cetak, bukan kartu aplikasi yang membulat. |
| Tanpa ikon dekoratif | Tidak ada ikon yang membawa informasi yang belum ditulis teks, jadi tidak ada yang perlu dikarang. |
| Monospace hanya untuk rumus dan nama berkas | Itu teks teknis yang harus terbaca sebagai kode, bukan gaya terminal. |
| Tanda merek berupa huruf R pada bidang bata | Logo belum ditentukan, jadi dipakai tanda teks sederhana, bukan ilustrasi yang dikarang. |
| Gerak hanya hover dan transisi pendek | MOTION 1: gerak membantu umpan balik, bukan menarik perhatian. |
| Nomor langkah | Motif berulang yang membuat halaman terasa satu terbitan. |
| Tanpa label kecil di atas judul | Label kicker di atas heading mengulang judul dan sudah menjadi pola hero yang generik; judul membawa beratnya sendiri. |

## Tipografi

- Judul memakai Fraunces, termasuk judul film dan angka besar.
- Teks isi, label, dan tombol memakai Karla.
- Keduanya disajikan dari origin sendiri sebagai WOFF2, tanpa CDN pihak ketiga.
- Skala memakai `clamp()` agar judul tetap proporsional dari 390 sampai 1440 piksel.
- Teks isi halaman metode dibatasi 64ch supaya baris tetap di bawah 80 karakter.

## Warna

| Token | Nilai | Pemakaian |
| --- | --- | --- |
| `--paper` | `#f2ebdd` | Latar utama |
| `--paper-soft` | `#f7f2e8` | Bidang sekunder dan kartu |
| `--paper-deep` | `#e7dcc7` | Footer dan bilah skor |
| `--ink` | `#191713` | Teks utama dan blok gelap |
| `--ink-soft` | `#4a443a` | Teks isi sekunder |
| `--muted` | `#665c4e` | Metadata dan catatan |
| `--brick` | `#a33b26` | Satu aksen: tautan, fokus, skor |
| `--line` | `#8f7f65` | Garis pemisah |

Tidak ada gradient, glow, atau glassmorphism. Warna dipakai sebagai bidang dan garis, sesuai bahan cetak. Kertas hangat ini adalah bahan cetak yang dipilih, bukan latar krem default; kontrasnya diukur di bawah.

## Kontras terukur

Rasio dihitung dari nilai token, ambang WCAG AA 4,5:1 untuk teks normal.

| Pasangan | Rasio | Status |
| --- | --- | --- |
| Tinta pada kertas | 15,09:1 | Lulus |
| Tinta lembut pada kertas | 8,12:1 | Lulus |
| Tinta lembut pada kertas dalam | 7,09:1 | Lulus |
| Muted pada kertas | 5,52:1 | Lulus |
| Muted pada kertas dalam | 4,82:1 | Lulus |
| Bata pada kertas | 5,51:1 | Lulus |
| Kertas pada bata | 5,51:1 | Lulus |
| Kertas pada bata gelap | 8,04:1 | Lulus |
| Kertas dalam pada tinta | 13,18:1 | Lulus |

Semua pasangan teks yang dipakai di antarmuka lulus ambang AA.

## Fokus dan gerak

- Fokus keyboard memakai outline 3 piksel berwarna bata, terlihat di latar terang maupun gelap.
- Skip link muncul saat fokus dan memindahkan fokus ke `main`.
- Transisi dibatasi pada satu gerak poster saat hover, 180 milidetik.
- `prefers-reduced-motion: reduce` mematikan transisi dan animasi.

## Yang dihindari

- Gradient ungu-biru, glow, dan glassmorphism.
- Kartu fitur seragam dan bagian "tiga langkah" bergaya template.
- Ikon sparkle, bintang, atau robot.
- Kicker atau label kecil di atas judul.
- Angka pemasaran tanpa sumber.
- Tema gelap sebagai default tanpa alasan merek.
