# Perubahan — Gabung Quiz ke Index, Animasi Flip, & Perbaikan Dashboard

Tanggal: 12 November 2026

## 1. Quiz digabung ke `index.html` (dulu `quiz.html` terpisah)

- Kartu kuesioner dari `quiz.html` sekarang ada di halaman utama,
  di section `#kuesioner` (sebelah kanan teks "Jawab 12 Pertanyaan...").
- Desain kartu mengikuti contoh yang dikirim: progress 12 segmen,
  tombol tutup (×), `QUESTION 01 / 12`, `KRITERIA MINAT`,
  `SELECT ONLY ONE`, pilihan radio 1–5, tombol `Back` dan `Next` hijau.
- File yang dihapus karena sudah digabung:
  `templates/quiz.html`, `static/quiz.css`, `static/quiz.js`.
- Isi penggantinya: `static/quiz-section.css` (gaya kartu, scoped di
  bawah `#kuesioner` supaya landing lain tidak berubah) dan
  `static/quiz-section.js` (logika quiz).
- **Setting tidak berubah:** 12 pertanyaan dan teksnya sama persis,
  skala 1–5 sama, format jawaban yang dikirim ke
  `/submit-questionnaire` sama (`answers_json` berisi
  `question_id`, `criterion`, `alternative`, `score`).
  Perhitungan AHP-TOPSIS di `app.py` tidak diubah.

## 2. Animasi flip kartu

- Saat pindah pertanyaan (Next maupun Back), kartu memutar ke samping
  (`rotateY`, perspektif 3D) sambil memudar, isinya diganti di tengah
  putaran, lalu kartu memutar kembali ke posisi semula.
- Tombol tutup (×) mengulangi kuesioner dari awal (dengan konfirmasi
  bila sudah ada jawaban).
- Bila browser disetel `prefers-reduced-motion`, flip dimatikan dan
  pertanyaan langsung berganti.

## 3. Alur web (quiz → sign up / sign in → dashboard)

```
Buka website (/) → isi 12 pertanyaan di halaman utama
  → selesai → diarahkan ke /login
    → belum punya akun: tab "Sign Up" (daftar)
    → sudah punya akun: tab "Sign In" (masuk)
  → langsung ke dashboard (/dashboard/<id>) dan nilainya tampil
```

- Tombol hero "Mulai Sekarang" dan CTA bawah sekarang mengarah ke
  `#kuesioner` (dulu ke halaman `/quiz`).
- Langkah "Cara Kerja" disesuaikan urutannya: 1) Isi Kuesioner,
  2) Daftar / Masuk, 3) Sistem Menghitung, 4) Lihat Hasil di Dashboard.
- Route `/quiz` lama tetap ada tapi mengarahkan ke `/#kuesioner`,
  supaya bookmark/link lama tidak rusak.
- Kalau jawaban gagal diproses server, pengguna dikembalikan ke
  `/#kuesioner` dan pesan error-nya tampil di atas kartu quiz.

## 4. Bug yang diperbaiki: nilai tidak muncul di dashboard

**Gejala:** sesudah isi quiz lalu masuk dashboard, nilainya kosong
("Belum ada data untuk ditampilkan"). Baru muncul setelah logout
lalu login lagi.

**Penyebab:** sesudah quiz disimpan, server mengarahkan ke route
`result()` (`/dashboard/<id>`). Route itu me-render `dashboard.html`
tapi hanya mengirim `assessment`, `ranking`, dan `recommended` —
padahal template butuh `latest`, `assessments`, `user_name`,
`user_email`, `initials`, `alternatives`, `criteria`, dan `weights`.
Akibatnya semua panel kosong. Logout lalu login lagi "memperbaiki"
karena route `dashboard()` (`/dashboard`) memang mengirim konteks
lengkap dari database.

**Perbaikan (`app.py`):** dibuat helper `dashboard_context()` yang
menyusun konteks lengkap dashboard. Route `dashboard()` dan
`result()` sekarang sama-sama memakainya — `result()` hanya
menjadikan assessment yang baru disimpan sebagai `latest`, jadi
halaman hasil menampilkan data yang sama persis dengan `/dashboard`.

## 5. Cara menjalankan

```bash
pip install -r requirements.txt
python app.py
```

Lalu buka `http://127.0.0.1:5000/`.

## 6. Pengujian yang sudah dilakukan

- Tes otomatis (Flask test client, database SQLite lokal):
  - Alur A (login dulu → isi quiz): dashboard hasil langsung
    menampilkan nama, angka preferensi, grafik, dan riwayat.
  - Alur B (isi quiz anonim → daftar → login): dashboard hasil
    langsung menampilkan nilai, tanpa perlu logout/login lagi.
  - `/quiz` mengarah ke `/#kuesioner` (302).
- Tes browser sungguhan (Chromium): buka `/`, isi 12 pertanyaan
  (flip terlihat saat pindah soal), sign up, sign in, dashboard
  menampilkan rekomendasi Artificial Intelligence 1,000 beserta
  skor per kriteria dan riwayat — tanpa error JavaScript dari kode
  project (hanya CDN Font Awesome di halaman login yang tidak
  terjangkau dari VM tes ini).
- Tampilan dicek di desktop (1280px) dan HP (390px).

---

# Perubahan lanjutan — 13 November 2026

## 1. Sesudah isi quiz, diarahkan ke login dulu (bila belum login)

- `submit_questionnaire()` di `app.py`: hasil quiz disimpan sementara
  di session (`pending_assessment`), lalu pengguna yang belum login
  diarahkan ke `/login` dengan pesan "Kuesioner berhasil diselesaikan.
  Silakan login untuk melihat hasil."
- Hasil baru disimpan ke database saat pengguna login atau daftar
  (`save_pending_assessment()` dipanggil dari route `login` dan
  `register`), lalu diarahkan ke dashboard.
- Pengguna yang sudah login langsung masuk dashboard sesudah quiz,
  dan nilainya langsung tampil (berkat perbaikan konteks dashboard).
  Jadi login/register hanya muncul bila memang belum login / belum
  punya akun — quiz di index tidak butuh login dulu.
- Catatan revisi: sempat dibuat "selalu ke login dulu" untuk semua
  pengguna, tapi itu keliru — sudah dikembalikan ke alur di atas
  (lihat "Klarifikasi alur" di bawah).

## 2. Timestamp riwayat kuesioner diperbaiki (WIB)

- **Penyebab:** `created_at` disimpan sebagai waktu UTC (naif), tapi
  `dashboard.html` menampilkannya mentah dengan `strftime`, jadi jam
  riwayat tertinggal 7 jam dari WIB (dan tanggalnya bisa geser sehari
  bila isi quiz lewat tengah malam WIB).
- **Perbaikan:** tanggal/jam di profil ("Kuesioner terakhir diisi
  pada ...") dan di riwayat sekarang memakai filter `wib` yang sudah
  ada di `app.py` (UTC → WIB, `Asia/Jakarta`), dan riwayat diberi
  label `WIB`, mis. `12/11/2026, 23:45 WIB`.

## 3. Grafik "Nilai Kedekatan Konsentrasi" diubah menjadi pie

- Bar horizontal per konsentrasi diganti diagram pie (donut) murni
  CSS `conic-gradient`, tanpa library tambahan.
- Besar irisan sebanding dengan nilai preferensi (Ci) tiap
  konsentrasi; warnanya sama seperti bar lama (AI pink, Software
  Development hijau, Computer Network hitam).
- Tengah donut menampilkan nilai tertinggi beserta nama singkat
  konsentrasinya; legenda di samping pie menampilkan nama, nilai Ci,
  dan persentase irisan tiap konsentrasi.
- Data pie dihitung di `dashboard_context()` (`app.py`) dan dikirim
  sebagai `pie` + `pie_gradient`; gaya pie ada di `dashboard.css`.
  Bila semua nilai Ci 0 (semua jawaban sama), irisan ditampilkan sama
  besar supaya pie tetap terbaca.
- Grafik "Skor Anda per Kriteria" tetap memakai bar, karena bentuk
  itu memang untuk membandingkan skor 1–5 per kriteria.

## 4. Pengujian perubahan ini

- Tes otomatis (Flask test client, SQLite lokal):
  - Pengguna yang sudah login isi quiz → diarahkan ke `/login`
    (bukan dashboard), dan belum ada baris assessment di database
    sebelum login; sesudah login, dashboard langsung menampilkan nilai.
  - Pengguna anonim isi quiz → `/login` → daftar → login → dashboard
    menampilkan nilai.
  - Timestamp: assessment dengan `created_at` 12/11/2026 16:45 UTC
    tampil sebagai `12/11/2026, 23:45 WIB` di riwayat.
  - Pie: dashboard mengandung `conic-gradient` dengan irisan
    72,2% / 27,8% / 0,0% untuk jawaban tes (AI 1,000; SD 0,385;
    CN 0,000).
- Tes browser sungguhan (Chromium): login → isi quiz di halaman utama
  → diarahkan ke login → sign in → dashboard menampilkan pie dan
  riwayat berlabel WIB, dicek di desktop dan HP.

---

# Klarifikasi alur — 13 November 2026

Alur yang benar (bukan login dulu baru quiz):

```
Buka web (/) -> langsung index, quiz dulu di index (tanpa login)
  -> sesudah quiz:
       - sudah login       -> langsung simpan, masuk dashboard, nilai tampil
       - belum login       -> halaman login / register
            - sudah punya akun -> Sign In  -> dashboard, nilai tampil
            - belum punya akun -> Sign Up  -> langsung login otomatis
                                                -> dashboard, nilai tampil
```

Perubahan untuk alur ini:

1. **Quiz tidak butuh login.** Route `/` selalu menampilkan index
   dengan kuesioner, tanpa login dulu. Login/register baru muncul
   sesudah quiz, dan hanya bila pengguna belum login.
2. **Daftar langsung login otomatis.** Route `register()` di `app.py`
   dulu mengarahkan kembali ke `/login` ("Registrasi berhasil!
   Silakan login."), sehingga pengguna harus mengetik email/password
   lagi. Sekarang sesudah akun dibuat, session langsung diisi dan
   pengguna masuk: bila ada `pending_assessment`, hasilnya disimpan
   lalu masuk dashboard (`/dashboard/<id>`); bila tidak ada, masuk
   `/dashboard`. Jadi "register dulu kalau belum punya akun, abis itu
   baru masuk ke dashboard" benar-benar terjadi tanpa login kedua.
3. **Yang sudah login tidak disuruh login ulang.** Sempat diterapkan
   "sesudah quiz selalu ke login dulu" untuk semua pengguna; itu
   sudah dicabut karena login ulang itu bukan bagian dari alur.
   Pengguna yang sudah login sesudah quiz langsung ke dashboard, dan
   nilainya langsung tampil karena konteks dashboard sudah lengkap
   (perbaikan bug sebelumnya).

Pengujian alur ini:

- Tes otomatis (Flask test client, SQLite lokal):
  - Sudah login isi quiz → langsung `/dashboard/<id>` dengan nilai
    dan pie, tanpa mampir ke login.
  - Anonim isi quiz → `/login`; daftar (Sign Up) → langsung
    `/dashboard/<id>` dengan nilai, tanpa login kedua; belum ada
    assessment di database sebelum daftar.
  - Anonim isi quiz → `/login`; sign in → `/dashboard/<id>`.
  - Buka `/` tanpa login → 200, kartu quiz tampil.
- Tes browser sungguhan (Chromium): buka `/` → isi 12 pertanyaan →
  `/login` → Sign Up → langsung dashboard dengan pie dan riwayat WIB;
  lalu logout, isi quiz lagi sebagai anonim → Sign In → dashboard.

---

# Fitur unduh hasil + dashboard admin — 13 November 2026

## 1. Unduh hasil quiz (dashboard pengguna)

- Di dashboard, panel "Rekomendasi untuk Anda" sekarang punya tombol
  **Unduh Hasil (PDF)** dan tautan **Lihat Kwitansi Hasil Tes**;
  tiap baris Riwayat Kuesioner juga punya tautan **Kwitansi** dan
  **Unduh PDF**.
- Unduhan berupa file PDF asli (`Hasil-Tes-<Nama>-<id>.pdf`) yang
  dibuat server dengan ReportLab (ditambahkan ke `requirements.txt`),
  bukan sekadar halaman print.
- Ada juga halaman kwitansi layar (`/hasil/<id>`, `receipt.html` +
  `receipt.css`) dengan tombol Kembali, Unduh PDF, dan Cetak
  (print stylesheet ikut menjaga tampilannya saat dicetak).
- Yang boleh melihat/mengunduh satu hasil hanyalah pemiliknya atau
  admin; pengguna lain mendapat 404.

## 2. Kwitansi "HASIL TES" (mengikuti desain contoh)

- Judul besar **HASIL TES** + tanda bintang, latar navy, kartu putih
  dengan dekorasi navy di tepinya — sama seperti contoh
  "TANDA TERIMA PEMBAYARAN".
- **Telah Diterima Dari : sokin.com**
- **Nama :** nama pengguna
- **Sejumlah diganti Hasil Konsentrasi :** konsentrasi rekomendasi
- **Keterangan Pembayaran diganti** tabel 3 alternatif
  (Artificial Intelligence, Software Development, Computer Network)
- **Jumlah = hasil perangkingan** tiap alternatif
  ("Peringkat 1 — 0,850" dst.); baris bawah tabel menampilkan
  Hasil Konsentrasi.
- **"Hormat Kami" dihapus** (tidak ada blok tanda tangan).
- Catatan: "Hasil tes telah dihitung dengan metode AHP-TOPSIS dan
  dinyatakan sah." Tanggal memakai nama bulan Indonesia
  (mis. "13 NOVEMBER 2026").

## 3. Dashboard admin (`/admin`)

- Halaman admin dengan bahasa desain yang sama (latar navy, kartu
  putih, kepala tabel gelap, judul **HASIL TES**).
- Isinya: statistik (Total Pengguna, Total Kuesioner, Konsentrasi
  Terpopuler), Distribusi Hasil Konsentrasi, filter (cari nama/email
  + filter konsentrasi), dan tabel **semua** hasil tes dari semua
  pengguna (Nama, Email, Hasil Konsentrasi, Nilai Tertinggi, Tanggal
  WIB) dengan aksi **Lihat** (kwitansi) dan **Unduh PDF** per baris.
- Akses: hanya pengguna admin. Yang belum login diarahkan ke login;
  pengguna biasa diarahkan ke dashboard dengan pesan
  "Halaman ini hanya untuk admin."
- Peran admin: kolom baru `is_admin` di tabel `users`. Karena
  `db.create_all()` tidak menambah kolom ke tabel yang sudah ada,
  saat aplikasi jalan kolom ini ditambahkan otomatis bila belum ada
  (berlaku untuk Supabase maupun SQLite lokal).
- Akun admin awal dibuat otomatis bila belum ada admin sama sekali:
  dari `ADMIN_EMAIL` / `ADMIN_PASSWORD` di `.env`, atau bawaan
  **admin@nusaputra.ac.id / admin123** bila tidak diisi.
  **Segera ganti password akun ini sesudah login pertama** (atau isi
  `ADMIN_EMAIL` dengan email akun Boss sendiri di `.env`, lalu login
  dengan akun itu — akun tersebut otomatis dijadikan admin).
- Tautan "Admin" muncul di navbar index dan topbar dashboard hanya
  bila yang login adalah admin (`session["is_admin"]`).

## 4. Pengujian fitur ini

- Tes otomatis (Flask test client, SQLite lokal):
  - Akun admin awal ada (`admin@nusaputra.ac.id`, `is_admin=True`).
  - Alur lama tetap jalan (quiz → daftar auto-login → dashboard
    dengan tombol unduh).
  - Kwitansi HTML berisi HASIL TES, sokin.com, nama, 3 alternatif,
    dan tidak berisi "Hormat Kami".
  - PDF valid (`%PDF`, `Content-Disposition` attachment, nama file
    `Hasil-Tes-Budi_Tes-1.pdf`); teks PDF berisi judul, sokin.com,
    nama, Hasil Konsentrasi, 3 alternatif, dan AHP-TOPSIS.
  - Pengguna lain mendapat 404 saat membuka/unduh hasil orang lain.
  - `/admin`: anonim → login; pengguna biasa → dashboard + flash;
    admin → 200 dengan statistik dan tabel; filter konsentrasi dan
    cari nama bekerja; admin boleh unduh/lihat hasil siapa pun.
- Tes browser sungguhan (Chromium): 2 pengguna dibuat dengan hasil
  berbeda → login admin → `/admin` tampil → filter konsentrasi
  bekerja → Lihat kwitansi → Unduh PDF terunduh sebagai file PDF
  asli → Unduh Hasil (PDF) dari dashboard pengguna juga terunduh;
  tampilan admin dicek di desktop dan HP (390px), tanpa error
  JavaScript. PDF hasil unduhan juga dirender dan dicek tampilannya.

---

# Unduh Excel semua hasil + 1 quiz per email + reset admin — 13 November 2026

## 1. Unduh semua hasil tes sebagai Excel (dashboard admin)

- Tombol **Unduh Semua (Excel)** di panel tabel dashboard admin
  (`/admin/unduh-excel`, file `Semua-Hasil-Tes.xlsx`, dibuat dengan
  openpyxl — ditambahkan ke `requirements.txt`).
- Isi file: satu baris per hasil tes dengan kolom No., Nama, Email,
  Hasil Konsentrasi, nilai Ci tiap alternatif (Artificial
  Intelligence, Software Development, Computer Network — tiga angka
  di belakang koma), dan Tanggal (WIB). Baris judul diberi warna navy
  dengan teks putih.
- Unduhan **mengikuti filter yang sedang aktif** di dashboard admin
  (cari nama/email dan filter konsentrasi), jadi admin bisa mengunduh
  hasil yang sudah disaring bila perlu.
- Hanya admin yang boleh mengunduh; pengguna biasa diarahkan ke
  dashboard, yang belum login ke halaman login.

## 2. Satu email hanya bisa mengisi kuesioner satu kali

- Bila pengguna yang sudah punya hasil tes mencoba mengisi lagi
  (sudah login lalu submit), penyimpanan ditolak dan ia diarahkan ke
  dashboard dengan pesan: "Anda sudah pernah mengisi kuesioner. Satu
  email hanya bisa mengisi satu kali. Hubungi admin bila ingin
  mengulang tes." Jumlah hasil di database tetap 1.
- Jalur anonim juga dijaga: bila pengguna isi quiz dulu lalu login
  ke akun yang ternyata sudah punya hasil, hasil sementara (pending)
  dibuang dan hasil lama tidak tertimpa.
- Di halaman utama, kartu kuesioner diganti pemberitahuan "Anda sudah
  mengisi kuesioner" beserta hasil konsentrasinya dan tombol "Lihat
  Hasil Saya" untuk pengguna yang sudah login dan sudah mengisi;
  pengguna anonim dan pengguna yang belum mengisi tetap melihat kartu
  seperti biasa. (JavaScript kuesioner diberi penjaga bila kartu
  tidak dirender.)
- Penjelasan aturan yang sama juga ditambahkan di panel Riwayat
  Kuesioner pada dashboard pengguna.
- Dengan aturan ini tidak ada lagi data duplikat: satu email =
  maksimal satu baris hasil tes.

## 3. Reset data user oleh admin

- Setiap baris di tabel admin punya tombol **Reset** (dengan dialog
  konfirmasi). Route `POST /admin/reset/<user_id>`, hanya admin.
- Reset menghapus **seluruh** hasil tes pengguna itu beserta jawaban
  per soalnya; akun pengguna tetap ada, jadi ia bisa login dan
  mengisi kuesioner dari awal. Bila pengguna belum punya hasil,
  admin diberi pesan bahwa tidak ada yang direset.
- Reset oleh pengguna biasa atau yang belum login ditolak
  (diarahkan ke dashboard / login).

## 4. Pengujian fitur ini

- Tes otomatis (Flask test client, SQLite lokal):
  - Submit ulang saat login → ditolak dengan flash, tetap 1 hasil.
  - Quiz anonim lalu login ke akun yang sudah punya hasil → pending
    dibuang, hasil lama (AI) tidak tertimpa.
  - Halaman utama: pemberitahuan tampil untuk yang sudah mengisi,
    kartu quiz tetap ada untuk anonim.
  - Reset admin: hasil + jawaban terhapus; sesudah reset pengguna
    bisa isi ulang dan hasil baru tersimpan.
  - Reset oleh non-admin/anonim ditolak.
  - Excel admin: file valid (header + baris + nilai Ci benar,
    mis. AI 0,000 / SD 1,000 / CN 0,335 untuk jawaban 2-5-3);
    Excel mengikuti filter konsentrasi dan cari nama; Excel
    non-admin ditolak; unduh PDF lama tetap jalan.
- Tes browser sungguhan (Chromium): Budi isi quiz pertama (AI) →
  buka halaman utama, kartu diganti pemberitahuan → admin unduh
  Excel (file `.xlsx` asli, bisa dibuka, 1 baris data) → admin
  Reset Budi (dialog dikonfirmasi, baris hilang) → Budi login lagi
  dan isi ulang (hasil baru SD); tanpa error JavaScript.

---

# Revert: aturan 1 quiz per email + reset dicabut, Excel dipertahankan — 13 November 2026

- Atas permintaan pengguna, aturan "satu email hanya bisa mengisi
  kuesioner satu kali" dicabut: penjaga di `submit_questionnaire()`
  dan `save_pending_assessment()` dihapus, kartu kuesioner di halaman
  utama tampil lagi seperti semula untuk semua pengguna (pemberitahuan
  "Anda sudah mengisi kuesioner" dan penjaga JavaScript-nya dihapus),
  dan catatan aturan tersebut di dashboard pengguna dihapus.
- Fitur reset admin juga dicabut: route `POST /admin/reset/<id>`
  dihapus (sekarang 404), tombol Reset per baris di tabel admin
  dihapus beserta CSS-nya. Pengguna bisa mengisi kuesioner berulang
  kali lagi seperti sebelum aturan itu ada; riwayat menampilkan
  semua hasil yang pernah disimpan.
- **Unduh Excel di admin dipertahankan** (`/admin/unduh-excel`,
  openpyxl tetap di `requirements.txt`, tombol "Unduh Semua (Excel)"
  dan helper query admin tetap ada) — termasuk mengikuti filter yang
  sedang aktif.
- Pengujian sesudah revert: isi ulang saat login tersimpan (2 hasil),
  quiz anonim lalu login tetap menyimpan pending (3 hasil), kartu quiz
  tampil lagi di halaman utama, route reset 404, Excel lengkap +
  terfilter + non-admin ditolak; tes ronde sebelumnya (kwitansi/PDF/
  akses admin) dijalankan ulang dan tetap lulus; tes browser
  sungguhan: isi ulang tersimpan (riwayat 2 hasil), admin unduh Excel
  (2 baris), tanpa tombol Reset per baris dan tanpa error JavaScript.
