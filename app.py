"""EduLibrary - Sistem Peminjaman Buku Kampus (Flask + SQLite)."""
import os, sqlite3
from datetime import datetime, timedelta
from functools import wraps
from flask import Flask, g, jsonify, redirect, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY", "ganti-di-produksi"),
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
DB = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "edulibrary.db"))
LOAN_DAYS, MAX_LOANS, FINE_PER_DAY = 7, 3, 1000

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, nama TEXT NOT NULL,
  password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN('admin','dosen','mahasiswa')), created_at TEXT);
CREATE TABLE IF NOT EXISTS books(id INTEGER PRIMARY KEY, kode TEXT UNIQUE NOT NULL, judul TEXT NOT NULL,
  penulis TEXT NOT NULL, kategori TEXT NOT NULL, tahun INTEGER NOT NULL, stok INTEGER NOT NULL CHECK(stok>=0));
CREATE TABLE IF NOT EXISTS queue(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  book_id INTEGER NOT NULL REFERENCES books(id), prioritas INTEGER NOT NULL, created_at TEXT NOT NULL,
  UNIQUE(user_id, book_id));
CREATE TABLE IF NOT EXISTS loans(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  book_id INTEGER NOT NULL REFERENCES books(id), borrowed_at TEXT NOT NULL, due_at TEXT NOT NULL,
  returned_at TEXT, fine INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS activity(id INTEGER PRIMARY KEY, waktu TEXT NOT NULL, text TEXT NOT NULL);
"""
SEED_BOOKS = [("B001","Struktur Data dan Algoritma","Abdul Kadir","Teknologi",2021,5),
 ("B002","Pengantar Ilmu Komputer","Sutarman","Teknologi",2020,2),("B003","Basis Data","Fathansyah","Teknologi",2018,4),
 ("B004","Pemrograman Web dengan PHP","Betha Sidik","Teknologi",2019,3),("B005","Kalkulus Jilid 1","Purcell","Matematika",2017,1),
 ("B006","Matematika Diskrit","Rinaldi Munir","Matematika",2016,6),("B007","Pengantar Manajemen","Hani Handoko","Ekonomi",2015,0),
 ("B008","Akuntansi Dasar","Warren","Ekonomi",2022,3)]

def now(): return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

def init_db():
    con = sqlite3.connect(DB); con.executescript(SCHEMA)
    if not con.execute("SELECT 1 FROM users").fetchone():
        for u, n, p, r in [("admin","Pustakawan","admin123","admin"),("mahasiswa","Budi Mahasiswa","mhs123","mahasiswa"),
                           ("dosen","Dr. Sari","dosen123","dosen")]:
            con.execute("INSERT INTO users(username,nama,password,role,created_at) VALUES(?,?,?,?,?)",
                        (u, n, generate_password_hash(p), r, now()))
        con.executemany("INSERT INTO books(kode,judul,penulis,kategori,tahun,stok) VALUES(?,?,?,?,?,?)", SEED_BOOKS)
    con.commit(); con.close()

def late_info(due_at, returned_at):
    """Hari keterlambatan (dibulatkan ke atas) dan denda."""
    fmt = "%Y-%m-%d %H:%M:%S"
    end = datetime.strptime(returned_at, fmt) if returned_at else datetime.now()
    delta = end - datetime.strptime(due_at, fmt)
    days = delta.days + (1 if delta.seconds else 0) if delta.total_seconds() > 0 else 0
    return days, days * FINE_PER_DAY

def log(text): db().execute("INSERT INTO activity(waktu,text) VALUES(?,?)", (now(), text))
def err(msg, code=400): return jsonify(error=msg), code
def me():
    return db().execute("SELECT id,username,nama,role FROM users WHERE id=?", (session.get("uid"),)).fetchone() if "uid" in session else None

def login_required(admin=False):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            u = me()
            if not u: return err("Silakan login terlebih dahulu.", 401)
            if admin and u["role"] != "admin": return err("Hanya admin yang boleh.", 403)
            g.user = u; return f(*a, **k)
        return w
    return deco

# ---------- Halaman ----------
@app.get("/")
def index(): return render_template("index.html") if me() else redirect("/login")
@app.get("/login")
def login_page(): return redirect("/") if me() else render_template("login.html")

# ---------- Auth ----------
@app.post("/api/login")
def login():
    d = request.get_json(silent=True) or {}
    u = db().execute("SELECT * FROM users WHERE username=?", (str(d.get("username","")).strip().lower(),)).fetchone()
    if not u or not check_password_hash(u["password"], str(d.get("password",""))): return err("Username atau password salah.", 401)
    session.clear(); session["uid"] = u["id"]; return jsonify(ok=True)

@app.post("/api/register")
def register():
    d = request.get_json(silent=True) or {}
    un, nama, pw, role = (str(d.get(k,"")).strip() for k in ("username","nama","password","role"))
    un = un.lower()
    if not (3 <= len(un) <= 20 and un.isalnum()): return err("Username 3-20 karakter huruf/angka.")
    if not nama: return err("Nama wajib diisi.")
    if len(pw) < 6: return err("Password minimal 6 karakter.")
    if role not in ("mahasiswa","dosen"): return err("Role tidak valid.")
    try:
        db().execute("INSERT INTO users(username,nama,password,role,created_at) VALUES(?,?,?,?,?)",
                     (un, nama, generate_password_hash(pw), role, now()))
    except sqlite3.IntegrityError: return err("Username sudah dipakai.")
    log(f"Anggota baru terdaftar: {nama} ({role})"); db().commit(); return jsonify(ok=True)

@app.post("/api/logout")
def logout(): session.clear(); return jsonify(ok=True)

@app.get("/api/me")
@login_required()
def whoami(): return jsonify(dict(g.user))

# ---------- Buku (CRUD) ----------
def book_data():
    d = request.get_json(silent=True) or {}
    try:
        b = dict(kode=str(d["kode"]).strip().upper(), judul=str(d["judul"]).strip(), penulis=str(d["penulis"]).strip(),
                 kategori=str(d["kategori"]).strip(), tahun=int(d["tahun"]), stok=int(d["stok"]))
    except (KeyError, ValueError): return None, "Data buku tidak lengkap / tidak valid."
    if not all([b["kode"], b["judul"], b["penulis"], b["kategori"]]): return None, "Semua field wajib diisi."
    if not 1000 <= b["tahun"] <= datetime.now().year + 1: return None, "Tahun terbit tidak valid."
    if b["stok"] < 0: return None, "Stok tidak boleh negatif."
    return b, None

@app.get("/api/books")
@login_required()
def books():
    return jsonify([dict(r) for r in db().execute("SELECT * FROM books ORDER BY id")])

@app.post("/api/books")
@login_required(admin=True)
def add_book():
    b, e = book_data()
    if e: return err(e)
    try: db().execute("INSERT INTO books(kode,judul,penulis,kategori,tahun,stok) VALUES(:kode,:judul,:penulis,:kategori,:tahun,:stok)", b)
    except sqlite3.IntegrityError: return err("Kode buku sudah ada.")
    log(f"Buku {b['kode']} ditambahkan"); db().commit(); return jsonify(ok=True), 201

@app.put("/api/books/<int:i>")
@login_required(admin=True)
def edit_book(i):
    b, e = book_data()
    if e: return err(e)
    try: c = db().execute("UPDATE books SET kode=:kode,judul=:judul,penulis=:penulis,kategori=:kategori,tahun=:tahun,stok=:stok WHERE id=%d" % i, b)
    except sqlite3.IntegrityError: return err("Kode buku sudah ada.")
    if not c.rowcount: return err("Buku tidak ditemukan.", 404)
    log(f"Buku {b['kode']} diperbarui"); db().commit(); return jsonify(ok=True)

@app.delete("/api/books/<int:i>")
@login_required(admin=True)
def del_book(i):
    d = db()
    if d.execute("SELECT 1 FROM loans WHERE book_id=? AND returned_at IS NULL", (i,)).fetchone() or \
       d.execute("SELECT 1 FROM queue WHERE book_id=?", (i,)).fetchone():
        return err("Buku masih dipinjam atau ada di antrean.")
    d.execute("DELETE FROM books WHERE id=?", (i,)); log("Sebuah buku dihapus"); d.commit(); return jsonify(ok=True)

# ---------- Antrean (urut: prioritas dosen -> FIFO) ----------
QSQL = """SELECT q.id,q.user_id,q.book_id,q.prioritas,q.created_at,u.nama,u.role,b.kode,b.judul,b.stok
          FROM queue q JOIN users u ON u.id=q.user_id JOIN books b ON b.id=q.book_id ORDER BY q.prioritas,q.id"""

@app.get("/api/queue")
@login_required()
def get_queue():
    out = []
    for pos, r in enumerate(db().execute(QSQL), 1):
        r = dict(r); r["posisi"] = pos; r["milik_saya"] = r["user_id"] == g.user["id"]
        if g.user["role"] != "admin" and not r["milik_saya"]: r["nama"] = "Anggota lain"
        out.append(r)
    return jsonify(out)

@app.post("/api/queue")
@login_required()
def enqueue():
    u, d = g.user, db()
    if u["role"] == "admin": return err("Admin tidak dapat meminjam. Gunakan akun anggota.")
    bid = (request.get_json(silent=True) or {}).get("book_id")
    if not d.execute("SELECT 1 FROM books WHERE id=?", (bid,)).fetchone(): return err("Buku tidak ditemukan.", 404)
    if d.execute("SELECT 1 FROM loans WHERE user_id=? AND book_id=? AND returned_at IS NULL", (u["id"], bid)).fetchone():
        return err("Anda sedang meminjam buku ini.")
    used = d.execute("SELECT (SELECT COUNT(*) FROM loans WHERE user_id=? AND returned_at IS NULL)+(SELECT COUNT(*) FROM queue WHERE user_id=?)",
                     (u["id"], u["id"])).fetchone()[0]
    if used >= MAX_LOANS: return err(f"Batas maksimal {MAX_LOANS} buku (pinjaman + antrean).")
    try: d.execute("INSERT INTO queue(user_id,book_id,prioritas,created_at) VALUES(?,?,?,?)",
                   (u["id"], bid, 1 if u["role"] == "dosen" else 2, now()))
    except sqlite3.IntegrityError: return err("Anda sudah mengantre untuk buku ini.")
    log(f"{u['nama']} masuk antrean"); d.commit(); return jsonify(ok=True), 201

@app.delete("/api/queue/<int:i>")
@login_required()
def cancel_queue(i):
    r = db().execute("SELECT user_id FROM queue WHERE id=?", (i,)).fetchone()
    if not r: return err("Antrean tidak ditemukan.", 404)
    if r["user_id"] != g.user["id"] and g.user["role"] != "admin": return err("Bukan antrean Anda.", 403)
    db().execute("DELETE FROM queue WHERE id=?", (i,)); log(f"{g.user['nama']} membatalkan antrean"); db().commit(); return jsonify(ok=True)

@app.post("/api/queue/process")
@login_required(admin=True)
def process_queue():
    d = db()
    for r in d.execute(QSQL).fetchall():            # antrean terdepan yang stoknya tersedia
        if r["stok"] > 0:
            due = (datetime.now() + timedelta(days=LOAN_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
            d.execute("UPDATE books SET stok=stok-1 WHERE id=?", (r["book_id"],))
            d.execute("INSERT INTO loans(user_id,book_id,borrowed_at,due_at) VALUES(?,?,?,?)", (r["user_id"], r["book_id"], now(), due))
            d.execute("DELETE FROM queue WHERE id=?", (r["id"],))
            log(f"{r['nama']} meminjam \"{r['judul']}\""); d.commit()
            return jsonify(ok=True, pesan=f"{r['nama']} berhasil meminjam \"{r['judul']}\". Jatuh tempo {due[:10]}.")
    return err("Tidak ada antrean yang bisa diproses (antrean kosong / stok habis).")

# ---------- Peminjaman & pengembalian ----------
@app.get("/api/loans")
@login_required()
def loans():
    q = """SELECT l.*,u.nama,b.kode,b.judul FROM loans l JOIN users u ON u.id=l.user_id JOIN books b ON b.id=l.book_id"""
    rows = db().execute(q + (" ORDER BY l.id DESC" if g.user["role"] == "admin" else " WHERE l.user_id=? ORDER BY l.id DESC"),
                        () if g.user["role"] == "admin" else (g.user["id"],))
    out = []
    for r in rows:
        r = dict(r)
        r["telat_hari"], f = late_info(r["due_at"], r["returned_at"])
        if not r["returned_at"]: r["fine"] = f
        out.append(r)
    return jsonify(out)

@app.post("/api/loans/<int:i>/return")
@login_required(admin=True)
def return_loan(i):
    d = db(); l = d.execute("SELECT * FROM loans WHERE id=?", (i,)).fetchone()
    if not l or l["returned_at"]: return err("Transaksi tidak ditemukan / sudah dikembalikan.", 404)
    days, fine = late_info(l["due_at"], None)
    d.execute("UPDATE loans SET returned_at=?,fine=? WHERE id=?", (now(), fine, i))
    d.execute("UPDATE books SET stok=stok+1 WHERE id=?", (l["book_id"],))
    log(f"Pengembalian transaksi TRX-{i}" + (f", denda Rp{fine:,}".replace(",", ".") if fine else "")); d.commit()
    return jsonify(ok=True, denda=fine, telat_hari=days)

# ---------- Anggota, statistik, riwayat ----------
@app.get("/api/users")
@login_required(admin=True)
def users():
    return jsonify([dict(r) for r in db().execute("""SELECT u.id,u.username,u.nama,u.role,u.created_at,
      (SELECT COUNT(*) FROM loans WHERE user_id=u.id AND returned_at IS NULL) AS aktif FROM users u ORDER BY u.id""")])

@app.get("/api/stats")
@login_required()
def stats():
    d = db(); one = lambda s: d.execute(s).fetchone()[0]
    return jsonify(total_buku=one("SELECT COUNT(*) FROM books"), total_stok=one("SELECT COALESCE(SUM(stok),0) FROM books"),
        antrean=one("SELECT COUNT(*) FROM queue"), aktif=one("SELECT COUNT(*) FROM loans WHERE returned_at IS NULL"),
        anggota=one("SELECT COUNT(*) FROM users WHERE role!='admin'"), total_denda=one("SELECT COALESCE(SUM(fine),0) FROM loans"),
        kategori=[dict(r) for r in d.execute("SELECT kategori k,COUNT(*) n FROM books GROUP BY kategori")],
        populer=[dict(r) for r in d.execute("SELECT b.judul k,COUNT(*) n FROM loans l JOIN books b ON b.id=l.book_id GROUP BY b.id ORDER BY n DESC LIMIT 5")])

@app.get("/api/history")
@login_required()
def history():
    return jsonify([dict(r) for r in db().execute("SELECT waktu,text FROM activity ORDER BY id DESC LIMIT 10")][::-1])

init_db()
if __name__ == "__main__": app.run(debug=True)
