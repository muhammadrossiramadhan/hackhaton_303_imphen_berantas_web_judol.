"""
scanner.py
OSINT evidence collector untuk Hackathon 303 (Berantas Web Ilegal di Indo).

PRINSIP: Hanya pengambilan PASIF (GET/HEAD). Tidak ada bypass login, tidak ada
tulis/ubah apa pun ke server target. Semua jenis pemeriksaan di sini memang
masuk daftar "Yang boleh dan dianjurkan" (Bagian 8 handbook) dan daftar
item_code resmi di Lampiran A.

PENTING: Tool ini membantu MENGUMPULKAN kandidat bukti, bukan MEMUTUSKAN skor
final. Handbook Bagian 4.3 & 9.2 melarang AI/skrip menentukan keputusan akhir
tanpa verifikasi manusia. Selalu cek ulang setiap klaim sebelum ditulis ke
claims.json yang sebenarnya.
"""

import re
import base64
import datetime as dt
from urllib.parse import urljoin, urlparse

import requests
import tldextract
import dns.resolver
import mmh3
from bs4 import BeautifulSoup

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Hackathon303-OSINT/1.0")
TIMEOUT = 10
HEADERS = {"User-Agent": UA}

# Path yang sering kebuka tanpa sengaja. Hanya dicek via GET, tidak ditulis.
OPEN_PATHS = {
    "DEEP_GIT": ["/.git/config", "/.git/HEAD"],
    "DEEP_ENV": ["/.env"],
    "DEEP_SQL": ["/backup.sql", "/db.sql", "/backup.zip", "/dump.sql"],
    "DEEP_LOG": ["/storage/logs/laravel.log", "/telescope/requests", "/horizon"],
    "DEEP_PMA": ["/phpmyadmin/", "/adminer.php"],
    "DEEP_DIRLIST": ["/uploads/", "/files/", "/backup/"],
}

KEYWORDS = [
    "slot gacor", "rtp live", "deposit", "withdraw", " wd ", "bonus new member",
    "togel", "pasaran", "judi online", "maxwin", "jackpot", "slot online",
]

TRACKER_PATTERNS = {
    "ga": re.compile(r"G-[A-Z0-9]{6,10}"),
    "gtm": re.compile(r"GTM-[A-Z0-9]{4,8}"),
    "adsense": re.compile(r"ca-pub-\d{10,}"),
    "meta_pixel": re.compile(r"fbq\(\s*['\"]init['\"]\s*,\s*['\"](\d{10,})['\"]\s*\)"),
}

SECRET_KEY_PATTERN = re.compile(
    r"(?i)\b(PASSWORD|PASSWD|SECRET\w*|API[_-]?KEY|APIKEY|TOKEN|PRIVATE[_-]?KEY|"
    r"DB_PASS\w*|AUTH[_-]?KEY)\s*=\s*([^\s'\"]+)"
)
# NIK (16 digit), nomor HP Indonesia, dan email — WAJIB diredaksi per halaman
# submission resmi imphnen.dev: "Data pribadi korban atau pengguna (NIK,
# nomor HP pribadi, alamat, email) dan kredensial wajib diredaksi." Ini
# sekarang KONFIRMASI PASTI dari UI submission, bukan lagi dugaan hati-hati
# menyikapi kontradiksi handbook Bagian 12 vs 9.2 #11 — dua pasal lama itu
# sudah terjawab oleh aturan form yang lebih baru ini.
PII_PATTERN = re.compile(
    r"\b\d{16}\b"                                  # NIK
    r"|\b(?:\+62|62|0)8[1-9][0-9]{6,10}\b"          # nomor HP Indonesia
    r"|[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}"                # email
)


def redact_secrets(text):
    """WAJIB (bukan opsional) per aturan submission resmi: redaksi kredensial
    (password/API key/token) DAN data pribadi pengguna (NIK/HP/email). Nama
    variabel kredensial tetap kelihatan (masih berguna sebagai konteks bukti),
    cuma isinya yang ditutup. Bank/e-wallet/NMID di halaman deposit yang
    memang terpampang publik TIDAK kena fungsi ini — itu boleh ditampilkan
    apa adanya, jadi tidak diproses di sini."""
    text = SECRET_KEY_PATTERN.sub(r"\1=[DIREDAKSI-kredensial, wajib per aturan submission]", text)
    text = PII_PATTERN.sub("[DIREDAKSI-data pribadi, wajib per aturan submission]", text)
    return text


PAYMENT_HINTS = {
    "qris_nmid": re.compile(r"\bID\d{10,}\b"),
    # Wajib ada pemisah spasi/dash antar kelompok digit (format tampilan nomor
    # VA asli, mis. "3901 0812 8899 1122") — rentetan digit TANPA pemisah
    # (longgar seperti sebelumnya) gampang nyasar ke angka acak di bundle JS
    # SPA, bukan nomor VA sungguhan.
    "va_prefix": re.compile(r"\b(\d{4})[\s-]\d{3,4}[\s-]\d{3,4}[\s-]\d{2,4}\b"),
    "bank_hint": re.compile(r"\b(BCA|BRI|BNI|MANDIRI|CIMB|PERMATA)\b", re.I),
    "ewallet_hint": re.compile(r"\b(DANA|OVO|GOPAY|SHOPEEPAY|LINKAJA)\b", re.I),
}


def now_iso():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def normalize_domain(raw):
    raw = raw.strip().lower()
    raw = re.sub(r"^https?://", "", raw)
    raw = re.sub(r"^www\.", "", raw)
    return raw.split("/")[0].split(":")[0]


def fetch(url):
    try:
        return requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException:
        return None


def get_registered_domain(domain):
    ext = tldextract.extract(domain)
    return f"{ext.domain}.{ext.suffix}" if ext.suffix else domain


def parse_signals_from_html(html):
    """Ekstrak keyword/tracker/payment dari HTML mentah. Dipisah jadi fungsi
    sendiri supaya bisa dipakai ulang baik untuk HTML statis (requests) maupun
    HTML hasil render JS (Selenium) — lihat rerender_with_js().

    PENTING: keyword & payment hint dicari di TEKS TERLIHAT saja (<script>/
    <style> dibuang dulu), bukan di HTML mentah. Kalau dicari di HTML mentah,
    kode JS yang ter-bundle (apalagi di situs SPA) penuh angka/string acak
    yang gampang nyasar ketangkep regex (mis. "2026" dari build id ketangkep
    sebagai prefix VA). Tracker ID (GA/GTM/AdSense) TETAP dicari di HTML
    penuh karena itu memang biasanya nongol di dalam <script> yang sengaja
    ditaruh di sana (gtag config, dsb), bukan noise."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    visible_text = soup.get_text(" ")

    lower = visible_text.lower()
    keywords_found = [k.strip() for k in KEYWORDS if k in lower]

    trackers = {}
    for name, pat in TRACKER_PATTERNS.items():
        found = sorted(set(pat.findall(html)))  # HTML penuh, termasuk <script>
        if found:
            trackers[name] = found

    payment_hints = {}
    for name, pat in PAYMENT_HINTS.items():
        found = sorted({m if isinstance(m, str) else m[0] for m in pat.findall(visible_text)})
        if found:
            payment_hints[name] = found[:10]

    return keywords_found, trackers, payment_hints


def looks_like_js_shell(html):
    """Heuristik: situs SPA (React/Vue/Next) biasanya ngirim HTML awal yang
    nyaris kosong (cuma <div id="app"></div> atau sejenisnya) — isi
    sebenarnya baru muncul setelah JavaScript jalan di browser. Kalau teks
    yang kelihatan di <body> sangat pendek, kemungkinan besar ini SPA dan
    requests biasa nggak bakal nemu keyword/tracker apa pun."""
    soup = BeautifulSoup(html, "html.parser")
    body = soup.find("body")
    text = body.get_text(strip=True) if body else ""
    return len(text) < 200


def rerender_with_js(domain, driver, wait_seconds=3):
    """Render ulang pakai Selenium (driver dari screenshot.make_driver())
    untuk situs SPA yang kontennya di-render di sisi client. Pakai driver
    yang sama dengan proses screenshot biar nggak buka-tutup browser
    berkali-kali (lebih cepat)."""
    import time
    url = f"https://{domain}"
    driver.get(url)
    time.sleep(wait_seconds)  # kasih waktu JS selesai render
    html = driver.page_source
    keywords_found, trackers, payment_hints = parse_signals_from_html(html)
    return {
        "keywords_found": keywords_found,
        "trackers": trackers,
        "payment_hints": payment_hints,
        "favicon_hash": get_favicon_hash(url, html),
        "js_rendered": True,
    }


def extract_signals(domain):
    """Ambil sinyal dari satu domain. Hasil = dict mentah, SEMUA masih harus
    diverifikasi manual sebelum jadi klaim di claims.json."""
    base = f"https://{domain}"
    resp = fetch(base)
    result = {
        "domain": domain,
        "checked_at": now_iso(),
        "reachable": resp is not None and resp.status_code < 500,
        "status_code": resp.status_code if resp is not None else None,
        "server_header": resp.headers.get("server") if resp is not None else None,
        "keywords_found": [],
        "trackers": {},
        "payment_hints": {},
        "favicon_hash": None,
        "open_paths": {},
        "mirror_candidates": [],
        "looks_like_spa": False,
        "js_rendered": False,
    }
    if resp is None:
        return result

    html = resp.text
    result["keywords_found"], result["trackers"], result["payment_hints"] = parse_signals_from_html(html)
    result["looks_like_spa"] = looks_like_js_shell(html)
    result["favicon_hash"] = get_favicon_hash(base, html)
    result["open_paths"] = check_open_paths(base, homepage_html=html)
    result["mirror_candidates"] = discover_mirrors(base, html)

    return result


def get_favicon_hash(base_url, html):
    """Hash favicon ala Shodan/Censys (base64 lalu mmh3) untuk mencocokkan
    operator yang sama di banyak domain (item KLASTER_SIG1/SIG2)."""
    fav_url = urljoin(base_url, "/favicon.ico")
    soup = BeautifulSoup(html, "html.parser")
    link = soup.find("link", rel=lambda v: v and "icon" in v.lower())
    if link and link.get("href"):
        fav_url = urljoin(base_url, link["href"])
    r = fetch(fav_url)
    if r is None or r.status_code != 200 or not r.content:
        return None
    b64 = base64.encodebytes(r.content)
    return mmh3.hash(b64)


def check_open_paths(base_url, homepage_html=None):
    """Cek status HTTP saja untuk path yang rawan ter-ekspos. Hanya GET,
    tidak ada aksi tulis.

    CATATAN: item DEEP_* ini sudah TIDAK DITERIMA oleh imphnen.dev (lihat
    CONTEXT.md), jadi hasil fungsi ini cuma informasi tambahan di
    signals_raw.json, BUKAN buat diklaim. Tetap dijaga akurasinya di sini:
    kalau homepage_html diberikan, path yang baru dicek dan isinya SAMA
    dengan homepage dilewati — itu tanda situs SPA yang balas halaman app
    yang sama untuk semua URL (catch-all route), bukan file yang beneran
    kebuka."""
    out = {}
    homepage_prefix = homepage_html[:300] if homepage_html else None
    for item_code, paths in OPEN_PATHS.items():
        for p in paths:
            r = fetch(urljoin(base_url, p))
            if r is not None and r.status_code == 200 and len(r.content) > 0:
                ctype = r.headers.get("content-type", "")
                raw_snippet = r.text[:500] if "text" in ctype or "json" in ctype else "(binary)"
                if homepage_prefix and raw_snippet[:300] == homepage_prefix:
                    continue  # SPA catch-all, bukan file beneran
                snippet = redact_secrets(raw_snippet) if raw_snippet != "(binary)" else raw_snippet
                out[item_code] = {"path": p, "snippet": snippet}
                break
    return out


def discover_mirrors(base_url, html):
    """'Pathfinding' sederhana: cari halaman link-alternatif/mirror lalu
    kumpulkan domain yang disebut di sana. Hanya 1 hop, read-only."""
    candidates = set()
    soup = BeautifulSoup(html, "html.parser")

    mirror_hints = ["link-alternatif", "linkalternatif", "/link", "/alternatif", "/mirror"]
    link_pages = [a["href"] for a in soup.find_all("a", href=True)
                  if any(h in a["href"].lower() for h in mirror_hints)]

    pages_to_scan = [base_url] + [urljoin(base_url, lp) for lp in link_pages[:3]]
    seen_pages = set()
    for page in pages_to_scan:
        if page in seen_pages:
            continue
        seen_pages.add(page)
        r = fetch(page)
        if r is None:
            continue
        psoup = BeautifulSoup(r.text, "html.parser")
        for a in psoup.find_all("a", href=True):
            parsed = urlparse(urljoin(page, a["href"]))
            if parsed.scheme.startswith("http") and parsed.netloc:
                d = normalize_domain(parsed.netloc)
                if d and d != normalize_domain(base_url):
                    candidates.add(d)
    return sorted(candidates)[:25]


def get_dns_info(domain):
    out = {"a": [], "ns": []}
    try:
        out["a"] = [r.to_text() for r in dns.resolver.resolve(domain, "A")]
    except Exception:
        pass
    try:
        out["ns"] = [r.to_text() for r in dns.resolver.resolve(domain, "NS")]
    except Exception:
        pass
    return out


def get_cert_sans(domain):
    """SAN sertifikat via crt.sh (certificate transparency), sesuai anjuran
    handbook (glosarium: crt.sh)."""
    try:
        r = requests.get(f"https://crt.sh/?q={domain}&output=json", timeout=15)
        if r.status_code != 200:
            return []
        entries = r.json()
        sans = set()
        for e in entries:
            for n in e.get("name_value", "").split("\n"):
                sans.add(n.strip().lower())
        return sorted(sans)
    except Exception:
        return []
