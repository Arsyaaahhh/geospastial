"""
AUTO-SCRAPER PROGRES FASIH SE2026 (UI BASED)
v4 – TAHAN BANTING (Full Browser Automation)

Strategi ketahanan:
  • TIDAK menggunakan requests, cookies, atau XSRF-TOKEN eksternal.
  • Murni mengendalikan browser via Playwright (Open Browser).
  • Setiap error di browser (timeout, element not found) -> retry navigasi.
  • Scraping tabel langsung dari antarmuka web (UI) hanya sampai tingkat Kecamatan.
"""

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
from playwright_stealth import Stealth
from paddleocr import PaddleOCR

import time
import traceback
import pandas as pd
import os
import re
from PIL import Image
import io
import numpy as np
from datetime import datetime
import random

# ==========================================
# KONSTANTA
# ==========================================
HASIL_FILE       = "Hasil_Progres_Kecamatan.xlsx"
URL_LOGIN        = 'https://fasih-sm.bps.go.id'
URL_DASHBOARD    = 'https://fasih-sm.bps.go.id/app/' 

# ── Retry & jeda ─────────────────────────────────────────────────────────────
MAX_RETRY               = 3            # max retry jika elemen tidak ditemukan
BROWSER_TIMEOUT_MS      = 5 * 60_000   # 5 menit timeout browser
NAV_TIMEOUT_MS          = 60_000       # timeout navigasi halaman
ELEMENT_TIMEOUT_MS      = 30_000       # timeout cari elemen

# ==========================================
# LOGGING HELPER
# ==========================================
def log(level: str, msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] [{level}] {msg}")

def log_exc(context: str):
    log("ERR", f"Exception di {context}:\n{traceback.format_exc()}")

# ==========================================
# INISIALISASI PaddleOCR
# ==========================================
try:
    OCR_ENGINE = PaddleOCR(use_angle_cls=True, lang='en')
    log("OK", "PaddleOCR siap.")
except Exception:
    log_exc("init PaddleOCR")
    OCR_ENGINE = None

# ==========================================
# CAPTCHA SOLVER
# ==========================================
CAPTCHA_IMG_SELECTORS = [
    'img[src*="captcha"]', 'img[alt*="captcha" i]',
    'img[id*="captcha" i]', 'img[class*="captcha" i]',
    'canvas[id*="captcha" i]', 'canvas[class*="captcha" i]',
    '.captcha img', '#captcha img', '[data-captcha] img',
]

CAPTCHA_INPUT_SELECTORS = [
    'input[name*="captcha" i]', 'input[id*="captcha" i]',
    'input[placeholder*="captcha" i]', 'input[placeholder*="kode" i]',
    'input[placeholder*="verifikasi" i]',
    '.captcha input', '#captcha input', '[data-captcha] input',
]

def screenshot_element_to_pil(page, selector: str):
    try:
        elem = page.query_selector(selector)
        if not elem:
            return None
        img_bytes = elem.screenshot(type='png', timeout=10_000)
        return Image.open(io.BytesIO(img_bytes)).convert('RGB')
    except Exception:
        return None

def ocr_image(pil_image: Image.Image) -> str:
    if OCR_ENGINE is None:
        return ""
    try:
        w, h = pil_image.size
        scale = max(1, 200 // max(h, 1))
        if scale > 1:
            pil_image = pil_image.resize((w * scale, h * scale), Image.LANCZOS)
        result = OCR_ENGINE.ocr(np.array(pil_image), cls=True)
        texts = []
        if result and result[0]:
            for line in result[0]:
                if line and len(line) >= 2:
                    text, conf = line[1][0], line[1][1]
                    if conf > 0.5:
                        texts.append(text)
        raw   = "".join(texts)
        clean = re.sub(r'[^A-Za-z0-9]', '', raw)
        log("OCR", f"raw='{raw}' -> clean='{clean}'")
        return clean
    except Exception:
        log_exc("ocr_image")
        return ""

def solve_captcha_with_paddle(page) -> bool:
    img_pil = None
    for sel in CAPTCHA_IMG_SELECTORS:
        img_pil = screenshot_element_to_pil(page, sel)
        if img_pil:
            log("CAP", f"Gambar captcha: '{sel}'")
            break
    if not img_pil:
        return False

    captcha_text = ocr_image(img_pil)
    if not captcha_text:
        log("CAP", "OCR kosong, captcha dilewati.")
        return False

    log("CAP", f"Teks captcha: '{captcha_text}'")
    for sel in CAPTCHA_INPUT_SELECTORS:
        try:
            elem = page.query_selector(sel)
            if elem:
                elem.click()
                elem.fill('')
                elem.type(captcha_text, delay=80)
                log("CAP", f"Teks diketik ke '{sel}'.")
                return True
        except Exception:
            pass
    log("CAP", "Input captcha tidak ditemukan.")
    return False

def find_and_solve_captcha(page, max_attempts: int = 3):
    for attempt in range(1, max_attempts + 1):
        solved = solve_captcha_with_paddle(page)
        if not solved:
            break
        for sel in ['button[id*="captcha" i]', 'button[class*="captcha" i]',
                    '.captcha button[type="submit"]', '#captcha button']:
            try:
                btn = page.query_selector(sel)
                if btn:
                    btn.click()
                    page.wait_for_load_state('networkidle', timeout=15_000)
                    log("CAP", f"Submit captcha: '{sel}'")
                    break
            except Exception:
                pass
        time.sleep(2)

# ==========================================
# UI AUTOMATION HELPERS
# ==========================================
def safe_wait_networkidle(page, timeout=NAV_TIMEOUT_MS):
    try:
        page.wait_for_load_state('networkidle', timeout=timeout)
    except PWTimeout:
        log("WARN", "networkidle timeout — lanjut saja.")
    except Exception:
        log_exc("safe_wait_networkidle")

def safe_goto(page, url, timeout=NAV_TIMEOUT_MS):
    try:
        page.goto(url, wait_until='networkidle', timeout=timeout)
    except PWTimeout:
        log("WARN", f"goto timeout: {url} — lanjut saja.")
    except Exception:
        log_exc(f"safe_goto({url})")

def safe_click_text(page, text, timeout=ELEMENT_TIMEOUT_MS):
    try:
        page.get_by_text(text).click(timeout=timeout)
        return True
    except Exception:
        log("WARN", f"Tidak bisa klik teks '{text}'.")
        return False

def safe_fill(page, placeholder, value, timeout=ELEMENT_TIMEOUT_MS):
    try:
        page.get_by_placeholder(placeholder).fill(value, timeout=timeout)
        return True
    except Exception:
        log("WARN", f"Tidak bisa isi placeholder '{placeholder}'.")
        return False

def safe_click_selector(page, selector, timeout=ELEMENT_TIMEOUT_MS):
    try:
        page.locator(selector).click(timeout=timeout)
        return True
    except Exception:
        log("WARN", f"Tidak bisa klik selector '{selector}'.")
        return False

# ==========================================
# BROWSER WORKFLOW
# ==========================================
def login_to_fasih(page, username, password):
    log("LOGIN", "Membuka halaman login...")
    safe_goto(page, URL_LOGIN)
    find_and_solve_captcha(page)

    log("LOGIN", "Klik SSO jika ada...")
    safe_click_text(page, 'Lanjutkan dengan SSO')
    safe_wait_networkidle(page)
    find_and_solve_captcha(page)

    log("LOGIN", "Mengisi kredensial...")
    if not safe_fill(page, 'Username', username):
        try:
            page.locator('input[name="username"]').fill(username)
        except: pass
        
    if not safe_fill(page, 'Password', password):
        try:
            page.locator('input[name="password"]').fill(password)
        except: pass
        
    find_and_solve_captcha(page)

    log("LOGIN", "Submit login...")
    if not safe_click_selector(page, '#kc-login'):
        safe_click_selector(page, 'input[type="submit"]')
        
    safe_wait_networkidle(page, timeout=60_000)
    find_and_solve_captcha(page)
    time.sleep(5)
    log("LOGIN", "Proses login selesai.")

def navigate_and_scrape_kecamatan(page, target_wilayah="Surabaya"):
    """
    Fungsi ini melakukan navigasi ke menu Sensus Ekonomi -> Laporan Progres
    dan melakukan scraping tabel hanya sampai level Kecamatan.
    """
    log("NAV", "Navigasi ke menu Sensus Ekonomi 2026...")
    
    # CATATAN: Ubah selector/teks ini sesuai dengan UI FASIH asli
    safe_click_text(page, "Sensus Ekonomi 2026")
    safe_click_text(page, "Pendataan")
    safe_click_text(page, "Petugas")
    safe_click_text(page, "Pencacah")
    
    safe_wait_networkidle(page)
    time.sleep(3)

    log("NAV", f"Filter wilayah ke: {target_wilayah} (opsional jika default sudah benar)")
    # Jika perlu memfilter dropdown ke level Provinsi/Kabupaten:
    # safe_click_selector(page, 'div.filter-kabupaten')
    # safe_click_text(page, target_wilayah)
    # safe_click_selector(page, 'button:has-text("Terapkan")')
    # safe_wait_networkidle(page)
    
    log("SCRAPE", "Mengambil data tabel Kecamatan...")
    # Asumsi tabel menampilkan daftar Kecamatan dan progresnya
    try:
        page.wait_for_selector('table', timeout=ELEMENT_TIMEOUT_MS)
    except:
        log("ERR", "Tabel tidak ditemukan di halaman.")
        return []

    # Ekstrak Headers
    headers = page.evaluate('''() => {
        const ths = Array.from(document.querySelectorAll('table thead th'));
        return ths.map(th => th.innerText.trim());
    }''')

    log("SCRAPE", f"Headers ditemukan: {headers}")

    # Ekstrak Baris
    rows = page.evaluate('''() => {
        const trs = Array.from(document.querySelectorAll('table tbody tr'));
        return trs.map(tr => {
            const tds = Array.from(tr.querySelectorAll('td'));
            return tds.map(td => td.innerText.trim());
        });
    }''')
    
    log("SCRAPE", f"Total baris (Kecamatan) ditemukan: {len(rows)}")
    
    # Gabungkan menjadi format Dictionary
    hasil = []
    if rows:
        # Jika header tidak cocok dengan panjang kolom, buat header dummy
        if not headers or len(headers) != len(rows[0]):
            headers = [f"Kolom_{i+1}" for i in range(len(rows[0]))]
            
        for r in rows:
            # Hindari baris kosong
            if not r or all(c == '' for c in r): 
                continue
            row_dict = dict(zip(headers, r))
            row_dict['Waktu_Scrape'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            hasil.append(row_dict)
            
    return hasil

# ==========================================
# ALUR EKSEKUSI UTAMA
# ==========================================
def main(username='cholis', password='alomar28'):
    log("START", "=== AUTO-SCRAPER UI FASIH SE2026 (Level Kecamatan) ===")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False, # <-- Browser selalu tampil di layar
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--start-maximized"
            ]
        )
        context = browser.new_context(no_viewport=True)
        page = context.new_page()
        
        try:
            Stealth().apply_stealth_sync(page)
        except Exception:
            log("WARN", "Stealth gagal diterapkan.")

        # 1. Login via Browser UI
        login_to_fasih(page, username, password)

        # 2. Navigasi & Scrape Tabel Kecamatan
        hasil_data = navigate_and_scrape_kecamatan(page, target_wilayah="Surabaya")

        # 3. Simpan Hasil
        if hasil_data:
            df = pd.DataFrame(hasil_data)
            df.to_excel(HASIL_FILE, index=False)
            log("OK", f"Data Kecamatan berhasil disimpan ke {HASIL_FILE}")
        else:
            log("WARN", "Tidak ada data yang berhasil diserap dari tabel UI.")
            
        # Biarkan browser tetap terbuka sebentar agar bisa dilihat hasilnya
        log("INFO", "Browser akan ditutup dalam 10 detik...")
        time.sleep(10)
        browser.close()

if __name__ == "__main__":
    main()
