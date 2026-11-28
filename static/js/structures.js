/* ===== STRUKTUR DATA EduLibrary =====
 * 1. Array        -> daftar buku (data.js)
 * 2. Queue        -> antrean peminjaman (FIFO)  -- varian PriorityQueue (Dosen didahulukan)
 * 3. Stack        -> riwayat aktivitas (LIFO)
 * 4. Hash Table   -> indeks kode buku, lookup O(1) rata-rata
 */
class Queue {
    constructor() { this.items = []; }
    enqueue(x) { this.items.push(x); }                    // O(1)
    dequeue() { return this.isEmpty() ? null : this.items.shift(); } // O(n)
    peek() { return this.isEmpty() ? null : this.items[0]; }
    isEmpty() { return this.items.length === 0; }
    size() { return this.items.length; }
    toArray() { return [...this.items]; }
    fromArray(a) { this.items = [...a]; }
}

// Priority Queue: prioritas kecil = lebih dulu; sama -> FIFO (stabil)
class PriorityQueue extends Queue {
    enqueue(x) {
        let i = this.items.length;
        while (i > 0 && this.items[i - 1].prioritas > x.prioritas) i--;
        this.items.splice(i, 0, x);
    }
}

class Stack {
    constructor(max = 50) { this.items = []; this.max = max; }
    push(x) { this.items.push(x); if (this.items.length > this.max) this.items.shift(); }
    pop() { return this.isEmpty() ? null : this.items.pop(); }
    peek() { return this.isEmpty() ? null : this.items[this.items.length - 1]; }
    isEmpty() { return this.items.length === 0; }
    toArray() { return [...this.items]; }
    fromArray(a) { this.items = [...a]; }
}

// Hash Table dengan separate chaining
class HashTable {
    constructor(size = 31) { this.size = size; this.buckets = Array.from({ length: size }, () => []); }
    hash(key) {
        let h = 0;
        for (let i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) % this.size;
        return h;
    }
    set(key, val) {
        const b = this.buckets[this.hash(key)];
        const e = b.find(p => p[0] === key);
        if (e) e[1] = val; else b.push([key, val]);
    }
    get(key) {
        const e = this.buckets[this.hash(key)].find(p => p[0] === key);
        return e ? e[1] : undefined;
    }
    has(key) { return this.get(key) !== undefined; }
    clear() { this.buckets = Array.from({ length: this.size }, () => []); }
}
