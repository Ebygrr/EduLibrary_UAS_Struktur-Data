let me = null, books = [], view = null, queueData = [];
const bookIndex = new HashTable();            // Hash Table: kode -> buku
const historyStack = new Stack();             // Stack: riwayat aktivitas
const pq = new PriorityQueue();               // Priority Queue: model antrean
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const rp = n => 'Rp' + Number(n).toLocaleString('id-ID');

async function api(url, method = 'GET', body) {
    const r = await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
    if (r.status === 401) { location.href = '/login'; throw new Error('401'); }
    const d = await r.json();
    if (!r.ok) { alert(d.error || 'Terjadi kesalahan'); throw new Error(d.error); }
    return d;
}
const act = async (...a) => { try { return await api(...a); } catch { return null; } };

document.addEventListener('DOMContentLoaded', async () => {
    me = await api('/api/me');
    $('u-nama').textContent = me.nama; $('u-role').textContent = me.role;
    document.body.classList.add('role-' + (me.role === 'admin' ? 'admin' : 'member'));
    $('book-form').addEventListener('submit', saveBook);
    await refreshAll();
});

async function refreshAll() {
    books = await api('/api/books');
    bookIndex.clear(); books.forEach(b => bookIndex.set(b.kode, b));
    view = null; renderBooks(books);
    await Promise.all([loadStats(), loadQueue(), loadLoans(), me.role === 'admin' ? loadUsers() : 0]);
}
function showSection(id) {
    document.querySelectorAll('section').forEach(s => s.classList.remove('active'));
    $(id).classList.add('active');
}
async function logout() { await api('/api/logout', 'POST'); location.href = '/login'; }

/* ===== DASHBOARD ===== */
function barChart(rows) {
    if (!rows.length) return '<p>Belum ada data.</p>';
    const max = Math.max(...rows.map(r => r.n), 1);
    return rows.map(r => `<div class="bar-row"><span class="bar-label">${esc(r.k)}</span><div class="bar-track"><div class="bar-fill" style="width:${r.n / max * 100}%"></div></div><span class="bar-val">${r.n}</span></div>`).join('');
}
async function loadStats() {
    const [s, h] = await Promise.all([api('/api/stats'), api('/api/history')]);
    $('s-buku').textContent = s.total_buku; $('s-stok').textContent = s.total_stok; $('s-antrean').textContent = s.antrean;
    $('s-aktif').textContent = s.aktif; $('s-anggota').textContent = s.anggota; $('s-denda').textContent = rp(s.total_denda);
    $('chart-kat').innerHTML = barChart(s.kategori); $('chart-pop').innerHTML = barChart(s.populer);
    historyStack.fromArray(h);
    const items = []; const tmp = new Stack(); tmp.fromArray(h);
    while (!tmp.isEmpty()) items.push(tmp.pop());   // pop = terbaru dulu (LIFO)
    $('history-list').innerHTML = items.map(x => `<li><span>${esc(x.waktu)}</span>${esc(x.text)}</li>`).join('') || '<li>Belum ada aktivitas.</li>';
    $('report-summary').innerHTML = `<p>${s.total_buku} judul, ${s.total_stok} eksemplar tersedia, ${s.aktif} sedang dipinjam, ${s.antrean} dalam antrean, total denda ${rp(s.total_denda)}.</p>`;
}

/* ===== KATALOG ===== */
function renderBooks(data) {
    view = data;
    $('book-body').innerHTML = data.length ? data.map(b => `<tr><td>${esc(b.kode)}</td><td>${esc(b.judul)}</td><td>${esc(b.penulis)}</td><td>${esc(b.kategori)}</td><td>${b.tahun}</td>
      <td>${b.stok > 0 ? b.stok : '<span class="bad">Habis</span>'}</td><td>${me.role === 'admin'
        ? `<button class="btn-edit" onclick="editBook(${b.id})">Edit</button><button class="btn-delete" onclick="deleteBook(${b.id})">Hapus</button>`
        : `<button class="btn-edit" onclick="borrow(${b.id})">${b.stok > 0 ? 'Pinjam' : 'Antre'}</button>`}</td></tr>`).join('')
        : '<tr><td colspan="7" class="empty">Data tidak ditemukan.</td></tr>';
}
async function saveBook(e) {
    e.preventDefault();
    const id = $('b-id').value;
    const body = { kode: $('b-kode').value, judul: $('b-judul').value, penulis: $('b-penulis').value, kategori: $('b-kategori').value, tahun: $('b-tahun').value, stok: $('b-stok').value };
    if (await act(id ? `/api/books/${id}` : '/api/books', id ? 'PUT' : 'POST', body)) { cancelEdit(); await refreshAll(); }
}
function editBook(id) {
    const b = books.find(x => x.id === id);
    $('b-id').value = b.id; $('b-kode').value = b.kode; $('b-judul').value = b.judul; $('b-penulis').value = b.penulis;
    $('b-kategori').value = b.kategori; $('b-tahun').value = b.tahun; $('b-stok').value = b.stok;
    $('b-cancel').style.display = 'inline-block'; window.scrollTo({ top: 0, behavior: 'smooth' });
}
function cancelEdit() { $('book-form').reset(); $('b-id').value = ''; $('b-cancel').style.display = 'none'; }
async function deleteBook(id) {
    if (confirm('Hapus buku ini?') && await act(`/api/books/${id}`, 'DELETE')) await refreshAll();
}
async function borrow(id) {
    if (await act('/api/queue', 'POST', { book_id: id })) { alert('Permintaan masuk antrean. Pustakawan akan memprosesnya.'); await refreshAll(); showSection('antrean'); }
}

/* ===== SEARCH & SORT (algoritma di algorithms.js) ===== */
const setInfo = t => $('algo-info').textContent = t;
function handleSearch() {
    const q = $('search-query').value.trim(); if (!q) return resetSearch();
    const algo = $('search-algo').value;
    if (algo === 'binary') $('search-type').value = 'kode';
    const adapted = books.map(b => ({ ...b, kodeBuku: b.kode, tahunTerbit: b.tahun }));
    const r = algo === 'binary' ? binarySearch(adapted, q) : linearSearch(adapted, q, $('search-type').value);
    renderBooks(r.results.map(x => books.find(b => b.id === x.id)));
    setInfo(`${algo === 'binary' ? 'Binary Search O(log n)' : 'Linear Search O(n)'}: ${r.results.length} hasil dalam ${r.steps} langkah.`);
}
function resetSearch() { $('search-query').value = ''; renderBooks(books); setInfo(''); }
function handleSort() {
    const algo = $('sort-algo').value;
    const src = (view && view.length ? view : books).map(b => ({ ...b, kodeBuku: b.kode, tahunTerbit: b.tahun }));
    const r = runSort(algo, src, $('sort-type').value, $('sort-dir').value === 'desc');
    renderBooks(r.data.map(x => books.find(b => b.id === x.id)));
    setInfo(`${SORTERS[algo].name} ${SORTERS[algo].big}: ${r.comparisons} perbandingan, ${r.ms.toFixed(3)} ms.`);
}

/* ===== ANTREAN ===== */
async function loadQueue() {
    queueData = await api('/api/queue');
    pq.fromArray([]); queueData.forEach(q => pq.enqueue(q));   // model Priority Queue di klien
    $('q-count').textContent = pq.size();
    const nx = pq.peek(); $('q-next').textContent = nx ? `${nx.nama} - ${nx.judul}` : '-';
    $('queue-body').innerHTML = queueData.length ? queueData.map(q => `<tr${q.milik_saya ? ' class="mine"' : ''}><td>${q.posisi}</td><td>${esc(q.nama)}</td><td>${esc(q.judul)}</td>
      <td>${q.prioritas === 1 ? '⭐ Dosen' : 'Mahasiswa'}</td><td>${q.stok > 0 ? '<span class="ok">Tersedia</span>' : '<span class="bad">Habis</span>'}</td>
      <td>${q.milik_saya || me.role === 'admin' ? `<button class="btn-delete" onclick="cancelQueue(${q.id})">Batalkan</button>` : ''}</td></tr>`).join('')
        : '<tr><td colspan="6" class="empty">Antrean kosong.</td></tr>';
}
async function cancelQueue(id) { if (confirm('Batalkan antrean ini?') && await act(`/api/queue/${id}`, 'DELETE')) await refreshAll(); }
async function processQueue() { const r = await act('/api/queue/process', 'POST'); if (r) { alert(r.pesan); await refreshAll(); } }

/* ===== PEMINJAMAN ===== */
async function loadLoans() {
    const loans = await api('/api/loans');
    $('loan-title').textContent = me.role === 'admin' ? 'Semua Peminjaman' : 'Peminjaman Saya';
    $('loan-body').innerHTML = loans.length ? loans.map(l => {
        const st = l.returned_at ? '<span class="ok">Dikembalikan</span>' : l.telat_hari ? `<span class="bad">Telat ${l.telat_hari} hari</span>` : 'Dipinjam';
        return `<tr><td>TRX-${l.id}</td><td>${esc(l.nama)}</td><td>${esc(l.judul)}</td><td>${l.borrowed_at.slice(0, 10)}</td><td>${l.due_at.slice(0, 10)}</td><td>${st}</td><td>${l.fine ? rp(l.fine) : '-'}</td>
        <td class="admin-only">${l.returned_at ? '' : `<button class="btn-edit" onclick="returnLoan(${l.id})">Kembalikan</button>`}</td></tr>`;
    }).join('') : '<tr><td colspan="8" class="empty">Belum ada peminjaman.</td></tr>';
}
async function returnLoan(id) {
    const r = await act(`/api/loans/${id}/return`, 'POST');
    if (r) { alert(r.denda ? `Dikembalikan. Terlambat ${r.telat_hari} hari, denda ${rp(r.denda)}.` : 'Buku berhasil dikembalikan.'); await refreshAll(); }
}
async function loadUsers() {
    const u = await api('/api/users');
    $('user-body').innerHTML = u.map(x => `<tr><td>${esc(x.username)}</td><td>${esc(x.nama)}</td><td>${x.role}</td><td>${x.aktif}</td><td>${x.created_at.slice(0, 10)}</td></tr>`).join('');
}

/* ===== BENCHMARK ===== */
function runBenchmark() {
    const n = Math.min(10000, Math.max(10, parseInt($('bench-n').value) || 2000));
    const data = Array.from({ length: n }, (_, i) => ({ id: i, kodeBuku: 'X' + i, judul: 'J' + Math.random().toString(36).slice(2, 8), penulis: 'P', stok: Math.floor(Math.random() * 1000), tahunTerbit: 2000 }));
    $('bench-body').innerHTML = Object.keys(SORTERS).map(a => { const r = runSort(a, data, 'stok');
        return `<tr><td>${SORTERS[a].name}</td><td>${SORTERS[a].big}</td><td>${r.comparisons.toLocaleString('id-ID')}</td><td>${r.ms.toFixed(2)}</td></tr>`; }).join('');
}
