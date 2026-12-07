"""
screenshot.py
Selenium headless screenshot + stempel URL & waktu, untuk memenuhi Bagian 8
butir 1 handbook ("kunjungi halaman publik, sertakan bar URL dan waktu").

CATATAN JUJUR: ini menempel teks URL+timestamp di atas gambar hasil render,
BUKAN tangkapan chrome browser asli dengan address bar kelihatan. Kalau mau
screenshot dengan address bar sungguhan untuk dossier final, jalankan dengan
headless=False di komputer yang ada GUI, lalu screenshot manual.

Pakai Google Chrome. Driver-nya diurus otomatis oleh Selenium Manager bawaan
Selenium 4.6+ (install Chrome dulu via: winget install -e --id Google.Chrome
— di beberapa laptop, deteksi Edge oleh Selenium Manager suka bermasalah dan
salah unduh driver Chrome walau yang diminta Edge; Chrome langsung lebih
stabil karena itu browser yang paling umum dites sama Selenium).
"""

import datetime as dt
from io import BytesIO

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from PIL import Image, ImageDraw, ImageFont


def make_driver(headless=True, width=1440, height=900):
    opts = Options()
    if headless:
        opts.add_argument("--headless=new")
    opts.add_argument(f"--window-size={width},{height}")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    # Tanpa `service=...` -> Selenium Manager otomatis cari Chrome yang
    # terinstal di komputer ini dan unduh chromedriver yang versinya cocok.
    return webdriver.Chrome(options=opts)


def capture(driver, url, out_path, wait_seconds=3):
    driver.get(url)
    driver.implicitly_wait(wait_seconds)

    png = driver.get_screenshot_as_png()
    img = Image.open(BytesIO(png)).convert("RGB")

    stamp = (f"{url}  |  diambil "
              f"{dt.datetime.now().astimezone().strftime('%d %b %Y %H:%M:%S %Z')}")
    canvas = Image.new("RGB", (img.width, img.height + 36), "white")
    canvas.paste(img, (0, 36))
    d = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 16)
    except Exception:
        font = ImageFont.load_default()
    d.rectangle([0, 0, img.width, 36], fill=(20, 20, 20))
    d.text((8, 8), stamp, fill="white", font=font)

    canvas.save(out_path, "PNG")
    return out_path
