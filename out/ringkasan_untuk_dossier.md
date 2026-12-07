# Dossier OSINT — Seed: `qq724ojp.com`

- **Submission ID**: `SUB-20261206-QQ724OJP` *(ganti jika dashboard memberikan ID berbeda)*
- **Tim**: `Tim Muhammad Rossi Ramadhan`
- **Kontak**: `muhammadrossiramadhan@gmail.com`
- **Seed Domain**: `qq724ojp.com`
- **Kategori Klaim**: `judol`
- **Waktu Temuan**: `2026-12-06T23:35:22+07:00`

---

## Halaman 1 — Ringkasan Eksekutif, Klaim, & Metode AI

### Daftar Klaim (`claims.json`)
| Item Code | Evidence Page | Keterangan |
|---|---:|---|
| `EVID_BASIC` | 2 | Aksesibilitas HTTP 200, DNS/NS Cloudflare, favicon hash, dan screenshot berstempel URL + waktu |
| `EVID_KEYWORD` | 3 | Kata kunci transaksi judi online (`deposit`, `withdraw`) hasil render JavaScript (SPA) |

- **Klaim Klaster**: Tidak ada (`[]`) — 0 kandidat mirror ditemukan pada pathfinding 1-hop.
- **Item Terlarang (`DEEP_*`)**: Tidak ada yang diklaim (sesuai ketentuan terbaru).

### Metode & Pemakaian AI
- **Alat Otomasi**: `python-requests`, `selenium`, `crt.sh`, `dnspython`, `networkx` (`run_hunt.py`).
- **Status Pemakaian AI (Netra)**: `run_hunt.py --seed qq724ojp.com --out out --use-netra` telah dijalankan untuk memanggil `deepseek/deepseek-v4.1-flash:uncensored` di `https://api.netraruntime.com/v1/chat/completions`, namun API key mengembalikan **403** (`this model requires access that this key does not have`) dan **402** (`insufficient credit`) pada `deepseek/deepseek-v4.1-flash`. Oleh karena itu, penetapan kategori dan verifikasi seluruh bukti dilakukan secara manual oleh tim.

---

## Halaman 2 — Bukti Teknis Dasar & Screenshot (`EVID_BASIC`)

- **Domain**: `qq724ojp.com`
- **Reachable**: `true` (HTTP `200`, header `server: cloudflare`)
- **Favicon Hash (mmh3)**: `-249294412`
- **DNS A Records**: `172.67.182.176`, `104.21.40.84`
- **DNS NS Records**: `itzel.ns.cloudflare.com.`, `yisroel.ns.cloudflare.com.`
- **Screenshot Berstempel**: `out/shot_qq724ojp_com.png`

---

## Halaman 3 — Bukti Kata Kunci & Analisis Konten SPA (`EVID_KEYWORD`)

- **Deteksi SPA / Render JS**: `looks_like_spa: true`, `js_rendered: true` (Selenium headless Chrome).
- **Kata Kunci Terdeteksi**: `deposit`, `withdraw`
- **Catatan Verifikasi**: Tidak ada item `DEEP_*` (`.git`/`.env`/log) yang diklaim atau dilampirkan.
