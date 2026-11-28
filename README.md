# EduLibrary - Sistem Peminjaman Buku Kampus
UAS Struktur Data - Universitas Pelita Bangsa. Stack: **Flask + SQLite** (backend), HTML/CSS/JS (frontend).

## Menjalankan (lokal)
```
pip install -r requirements.txt
python app.py        # buka http://127.0.0.1:5000
```
Database `edulibrary.db` dibuat otomatis beserta data awal.

Akun demo: `admin/admin123` (pustakawan), `mahasiswa/mhs123`, `dosen/dosen123`. Anggota baru bisa mendaftar sendiri di halaman login.
**Untuk produksi** set env `SECRET_KEY` (acak & panjang), dan ganti password admin.

## Fitur Sistem
- Login/registrasi, password di-hash, sesi aman, hak akses per role (admin / dosen / mahasiswa)
- Admin: CRUD buku, proses antrean, pencatatan pengembalian + denda otomatis, daftar anggota, laporan
- Anggota: cari buku, ajukan pinjam / antre, batalkan antrean, lihat pinjaman & denda sendiri
- Aturan: masa pinjam 7 hari, maks. 3 buku (pinjaman + antrean), denda Rp1.000/hari, tidak boleh hapus buku yang sedang dipinjam
- Dashboard statistik, grafik, riwayat aktivitas, benchmark algoritma

## Struktur Data & Algoritma (syarat UAS)
| Konsep | Penerapan |
|---|---|
| Array | Katalog & transaksi |
| Priority Queue | Antrean: dosen didahulukan, lalu FIFO (`structures.js`, urutan dijamin `ORDER BY prioritas,id` di DB) |
| Stack | Riwayat aktivitas (terbaru dulu, LIFO) |
| Hash Table | Indeks kode buku, lookup O(1) |
| Searching | Linear Search & Binary Search |
| Sorting | Bubble, Selection, Insertion, Merge, Quick + analisis Big-O |

## Deploy (contoh Render.com)
Build: `pip install -r requirements.txt` - Start: `gunicorn app:app` - Env: `SECRET_KEY`, dan `DB_PATH=/var/data/edulibrary.db` bila memakai persistent disk (tanpa disk, SQLite akan ter-reset saat redeploy di hosting gratis). Alternatif: PythonAnywhere (gratis, disk persisten).

## Struktur
`app.py` (API, DB, aturan bisnis) - `templates/` - `static/js/{structures,algorithms,app}.js` - `static/css/style.css`
