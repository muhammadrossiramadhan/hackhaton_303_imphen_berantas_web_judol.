# Hackathon 303 — OSINT Toolkit (scraping + pathfinding + Selenium)

Toolkit bantu kerja cepat untuk mengumpulkan **kandidat** bukti situs judol,
sesuai hal-hal yang memang dianjurkan handbook Bagian 8 dan item resmi di
Lampiran A. Tool ini **membantu**, tapi tim tetap yang memutuskan dan
memverifikasi — itu aturan main hackathon ini (Bagian 4.3 & 9.2).

## Apa yang dikerjakan tiap file

| File | Fungsi |
|---|---|
| `scanner.py` | Scraping pasif: keyword judol, tracker (GA/GTM/AdSense/Meta Pixel), petunjuk pembayaran, hash favicon ala Shodan, cek path yang kebuka (`.git`, `.env`, log, dll — hanya GET), dan "pathfinding" 1-hop ke halaman link-alternatif untuk menemukan domain mirror. |
| `cluster_score.py` | Bangun graf (networkx): node = domain, edge = sinyal yang sama (favicon/tracker/SAN). Komponen terhubung = kandidat klaster. Klaster ditolak otomatis kalau cuma disatukan NS pair/IP (sinyal lemah, sesuai Bagian 6.3). Lalu estimasi skor meniru logika cap 20/klaster & maks 4 klaster penuh (Bagian 6.1). |
| `screenshot.py` | Selenium headless, screenshot, lalu distempel teks URL + waktu persis di atas gambar. |
| `run_hunt.py` | Jalankan semuanya jadi satu pipeline dari satu seed domain. |

## Instalasi cepat

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

Perlu Google Chrome/Chromium terinstal di komputer kamu. `chromedriver`-nya
otomatis diunduh oleh `webdriver-manager`, jadi tidak perlu setting manual.

## Cara pakai

```bash
python run_hunt.py --seed contoh-slot123.xyz --out out/
```

Hasil di folder `out/`:
- `signals_raw.json` — semua data mentah per domain (buat verifikasi manual).
- `claims_draft.json` — draf `claims.json` dengan skema persis Lampiran B,
  tapi field `submission_id`, `team`, `contact`, `evidence_page` masih
  placeholder — **wajib kamu isi sendiri setelah cek manual**.
- `ringkasan_untuk_dossier.md` — rekap klaster valid vs klaster lemah +
  estimasi skor, tinggal kamu susun ulang jadi halaman dossier (lihat
  struktur Lampiran D).
- `shot_*.png` — screenshot tiap domain, ada stempel URL + waktu di atas
  gambar (bukan address bar asli — lihat catatan di `screenshot.py`).

## Yang TIDAK dilakukan tool ini (sengaja)

- Tidak login, tidak bypass auth, tidak brute force apa pun.
- Tidak menulis/mengubah apa pun di server target (tidak ada `DEEP_WRITE`
  otomatis — item itu wajib manual + wajib dikembalikan seperti semula).
- Tidak memutuskan skor final atau kategori — itu domain manusia.
- Tidak submit apa pun secara otomatis ke abuse desk/registrar — laporan
  abuse (`ACT_TICKET`, dll) tetap kamu kirim manual lalu catat nomor
  tiketnya.

## Checklist sebelum kamu tempel hasilnya ke submission asli

1. Buka `signals_raw.json`, cocokkan tiap klaim dengan isi aslinya — jangan
   percaya mentah-mentah ke scraper (sama seperti jangan percaya mentah ke
   AI, Bagian 9.2 #14).
2. Isi `evidence_page` di `claims_draft.json` sesuai halaman di dossier
   PDF kamu.
3. Isi `ai_used` dengan jujur: kamu pakai Claude untuk bikin toolkit ini,
   dan kalau kamu juga pakai DeepSeek Uncensored via Netra untuk klasifikasi/
   ekstraksi, sebutkan itu — ini wajib (Bagian 4.2), bukan basa-basi.
4. Kalau ada item `DEEP_*` yang kebuka (git/env/log), putuskan sendiri mana
   yang layak dan aman untuk dilampirkan (hindari data pribadi pihak ketiga
   yang tidak perlu — tetap ikuti akal sehat walau Bagian 12 cukup longgar).
5. Screenshot final sebaiknya kamu cek ulang satu-satu — pastikan bukan
   halaman yang sudah berubah/mati saat kamu submit.

Selamat mengejar deadline. 🚀
