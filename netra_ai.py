"""
netra_ai.py
Pemakaian WAJIB DeepSeek Uncensored via Netra (Bagian 4.2 handbook).

PENTING SOAL BATAS: hasil fungsi di sini adalah SARAN, bukan keputusan akhir.
- Bagian 4.3: "Dilarang menyuruh AI menentukan skor."
- Bagian 9.2 #10: "Memakai AI untuk menentukan keputusan akhir tanpa
  verifikasi" -> [KOREKSI]. "Menyalahkan AI saat bukti lemah" juga [KOREKSI].
Jadi: field category_claim final WAJIB diputuskan & dikonfirmasi manusia,
bukan ditulis otomatis dari keluaran fungsi ini.

Catatan toolkit: scraper (scanner.py, cluster_score.py) TIDAK memakai AI sama
sekali — itu murni regex/graph. Supaya submission memenuhi syarat wajib pakai
AI, panggil fungsi di modul ini minimal sekali per seed domain, lalu catat
hasilnya di field ai_used dan bagian "Metode" dossier.

Perlu env var NETRA_API_KEY (dari dashboard imphnen, dibagikan 5 Des 00.00 WIB).
"""

import os
import time
import json
import requests

ENDPOINT = "https://api.netraruntime.com/v1/chat/completions"
MODEL = "deepseek/deepseek-v4.1-flash:uncensored"
RPM_LIMIT_NOTE = "Batas 30 RPM per key — kena 429 itu bukan penalti, cukup beri jeda & ulangi."


def ask_netra(prompt, api_key=None, max_tokens=500, retries=3):
    api_key = api_key or os.environ.get("NETRA_API_KEY")
    if not api_key:
        raise RuntimeError("NETRA_API_KEY belum diset. Ambil dari dashboard imphnen.")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
    }
    last_err = None
    for attempt in range(retries):
        try:
            r = requests.post(ENDPOINT, headers=headers, json=payload, timeout=30)
        except requests.RequestException as e:
            last_err = e
            time.sleep(2)
            continue
        if r.status_code == 429:
            time.sleep(3 * (attempt + 1))  # lihat RPM_LIMIT_NOTE
            continue
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    raise RuntimeError(f"Netra gagal setelah {retries}x percobaan: {last_err}")


def suggest_category_and_summary(domain, signals):
    """SARAN kategori + ringkasan 2-3 kalimat dari sinyal yang terkumpul.
    WAJIB dicek & dikonfirmasi manusia sebelum masuk claims.json (Bagian 4.3,
    9.2 #10 & #14)."""
    prompt = (
        "Kamu membantu tim OSINT pada hackathon anti-judi-online. Berdasarkan "
        "data teknis berikut (hasil scraping pasif, BUKAN opini), berikan: "
        "(1) kategori_saran: salah satu dari judol / penipuan / ilegal_lain / "
        "tidak_yakin, dan (2) ringkasan: 2-3 kalimat Bahasa Indonesia yang "
        "netral dan faktual. Balas HANYA JSON valid: "
        '{"kategori_saran": "...", "ringkasan": "..."}\n\n'
        f"Domain: {domain}\n"
        f"Keyword yang ditemukan di halaman: {signals.get('keywords_found')}\n"
        f"Tracker iklan/analytics: {signals.get('trackers')}\n"
        f"Petunjuk instrumen pembayaran: {signals.get('payment_hints')}\n"
        f"Status HTTP: {signals.get('status_code')}\n"
    )
    raw = ask_netra(prompt)
    cleaned = raw.strip().strip("`")
    if cleaned.lower().startswith("json"):
        cleaned = cleaned[4:].strip()
    try:
        parsed = json.loads(cleaned)
        parsed.setdefault("kategori_saran", "tidak_yakin")
        parsed.setdefault("ringkasan", raw.strip())
        return parsed
    except Exception:
        return {"kategori_saran": "tidak_yakin", "ringkasan": raw.strip()}
