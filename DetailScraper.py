import time
import re
import uuid
import re
import html
import random
import string
import mysql.connector
import json
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# =========================
# CONFIG
# =========================
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'damarsoleh',
    'database': 'my_business'
}

# =========================
# INIT DRIVER
# =========================
chrome_options = Options()
chrome_options.add_argument("--start-maximized")
chrome_options.add_argument("--disable-blink-features=AutomationControlled")
# chrome_options.add_argument("--headless=new")  # aktifkan kalau mau tanpa UI

driver = webdriver.Chrome(options=chrome_options)

# =========================
# DB CONNECTION
# =========================
conn = mysql.connector.connect(**DB_CONFIG)
cursor = conn.cursor(dictionary=True)

# =========================
# HELPER FUNCTIONS
# =========================
def extract_lat_long(url):
    match = re.search(r'@(-?\d+\.\d+),(-?\d+\.\d+)', url)
    return (match.group(1), match.group(2)) if match else (None, None)

def extract_postcode(address):
    if not address:
        return None
    match = re.search(r'\b\d{5}\b', address)
    return match.group(0) if match else None


def clean_text(text):
    if not text:
        return None

    # decode HTML entities (&amp;, &nbsp;, dll)
    text = html.unescape(text)

    # hapus newline, tab
    text = re.sub(r'[\r\n\t]+', ' ', text)

    # hapus unicode invisible characters
    text = re.sub(r'[\u200b-\u200f\u202a-\u202e]', '', text)

    # hapus emoji & simbol aneh (optional, bisa di-tune)
    text = re.sub(r'[^\w\s\-\.,&()/]', '', text)

    # rapikan spasi
    text = re.sub(r'\s+', ' ', text).strip()

    return text
    
def safe_get_text(xpath_list):
    for xpath in xpath_list:
        try:
            raw = driver.find_element(By.XPATH, xpath).text
            return clean_text(raw)
        except:
            continue
    return None

def safe_get_attr(xpath_list, attr):
    for xpath in xpath_list:
        try:
            raw = driver.find_element(By.XPATH, xpath).get_attribute(attr)
            return clean_text(raw)
        except:
            continue
    return None

def get_address():
    # primary
    try:
        return driver.find_element(
            By.XPATH,
            '//button[@data-item-id="address"]//div[contains(@class,"fontBodyMedium")]'
        ).text
    except:
        pass

    # fallback aria-label
    try:
        addr = driver.find_element(
            By.XPATH,
            '//button[@data-item-id="address"]'
        ).get_attribute("aria-label")

        return addr.replace("Address:", "").strip()
    except:
        pass

    return None

def generate_uid():
    base = int(time.time() % 1000000)  # biar ada unsur waktu
    rand = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"{base}{rand}"

def normalize_phone(phone, country="MY"):
    if not phone:
        return None

    # hapus semua selain angka
    digits = re.sub(r'\D', '', phone)

    # =========================
    # MALAYSIA
    # =========================
    if country == "MY":
        # kalau sudah pakai 60
        if digits.startswith("60"):
            return "+" + digits
        
        # kalau mulai dengan 0 (lokal)
        if digits.startswith("0"):
            return "+60" + digits[1:]
        
        # fallback
        return "+60" + digits

    return "+" + digits

def get_opening_hours(driver):
    import re, json, time
    from selenium.webdriver.common.by import By

    days_order = [
        "Monday", "Tuesday", "Wednesday",
        "Thursday", "Friday", "Saturday", "Sunday"
    ]

    result = {}

    # =========================
    # SCROLL KE HOURS (BIAR RENDER)
    # =========================
    try:
        el = driver.find_element(By.XPATH, '//span[@aria-label="Hours"]')
        driver.execute_script("arguments[0].scrollIntoView(true);", el)
        time.sleep(2)
    except:
        pass

    # =========================
    # AMBIL ROW KHUSUS OPENING HOURS
    # =========================
    rows = driver.find_elements(
        By.XPATH,
        '//table[contains(@class,"eK4R0e")]//tr'
    )

    if not rows:
        return None

    # =========================
    # HELPER
    # =========================
    def convert(h, m, ap):
        h = int(h)
        if ap == 'pm' and h != 12:
            h += 12
        if ap == 'am' and h == 12:
            h = 0
        return f"{h:02d}:{m}"

    valid_days = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]

    # =========================
    # PARSE
    # =========================
    for row in rows:
        try:
            text = driver.execute_script("return arguments[0].innerText;", row)

            if not text:
                continue

            # FILTER hanya yang ada hari
            if not any(day in text for day in valid_days):
                continue

            # =========================
            # CLEAN TEXT
            # =========================
            text = text.replace('\u202f', ' ')
            text = text.replace('–', '-')
            text = re.sub(r'Hours.*', '', text)
            text = re.sub(r'\(.*?\)', '', text)

            # =========================
            # AMBIL DAY
            # =========================
            day_match = re.match(
                r'(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)',
                text
            )

            if not day_match:
                continue

            day = day_match.group(1)

            # =========================
            # CLOSED
            # =========================
            if "closed" in text.lower():
                result[day] = "Closed"
                continue

            # =========================
            # AMBIL MULTI RANGE
            # =========================
            matches = re.findall(
                r'(\d{1,2})\.(\d{2})\s*(am|pm)?\s*-\s*(\d{1,2})\.(\d{2})\s*(am|pm)',
                text.lower()
            )

            ranges = []

            for m in matches:
                h1, m1, ap1, h2, m2, ap2 = m

                if not ap1:
                    ap1 = ap2

                start = convert(h1, m1, ap1)
                end   = convert(h2, m2, ap2)

                ranges.append(f"{start}-{end}")

            if ranges:
                result[day] = ",".join(ranges)
            else:
                result[day] = "Closed"

        except:
            continue

    # =========================
    # SORT DAY
    # =========================
    sorted_result = {d: result.get(d) for d in days_order if d in result}

    # =========================
    # VALIDASI KOSONG
    # =========================
    if not any(sorted_result.values()):
        return None

    return json.dumps(sorted_result)
def get_photos(driver, max_photos=20):
    import json, time, re
    from selenium.webdriver.common.by import By

    photos = []

    # =========================
    # 1. CLICK "SEE PHOTOS"
    # =========================
    try:
        btn = driver.find_element(By.XPATH, '//button[contains(@class,"Dx2nRe")]')
        driver.execute_script("arguments[0].click();", btn)
        time.sleep(3)
    except:
        print("FAILED CLICK SEE PHOTOS")
        return None

    # =========================
    # 2. SCROLL PANEL FOTO
    # =========================
    for _ in range(10):
        driver.execute_script("window.scrollBy(0, 2000);")
        time.sleep(1)

    # =========================
    # 3. AMBIL CONTAINER FOTO
    # =========================
    items = driver.find_elements(By.XPATH, '//a[contains(@class,"MIgS0d")]')

    for item in items:
        try:
            aria = item.get_attribute("aria-label")

            # skip video
            if aria and "Video" in aria:
                continue

            # ambil div background image
            div = item.find_element(By.XPATH, './/div[contains(@class,"aHpZye")]')

            style = div.get_attribute("style")

            if not style:
                continue

            # =========================
            # EXTRACT URL DARI STYLE
            # =========================
            match = re.search(r'url\("([^"]+)"\)', style)

            if not match:
                continue

            url = match.group(1)

            # =========================
            # CLEAN SIZE PARAM
            # =========================
            clean_url = url.split("=")[0]

            if clean_url not in photos:
                photos.append(clean_url)

            if len(photos) >= max_photos:
                break

        except:
            continue

    # =========================
    # 4. CLOSE PANEL
    # =========================
    try:
        close_btn = driver.find_element(By.XPATH, '//button[@aria-label="Back"]')
        driver.execute_script("arguments[0].click();", close_btn)
        time.sleep(1)
    except:
        pass

    if not photos:
        return None

    return json.dumps(photos)
    
def click_about_tab():
    try:
        btn = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((
                By.XPATH,
                '//button[@role="tab" and .//div[text()="About"]]'
            ))
        )
        
        driver.execute_script("arguments[0].click();", btn)
        time.sleep(2)
        return True

    except Exception as e:
        print("Gagal klik About:", e)
        return False

def get_about():
    about_data = {}

    try:
        container = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((
                By.XPATH,
                '//div[contains(@aria-label,"About")]'
            ))
        )

        sections = container.find_elements(
            By.XPATH,
            './/div[contains(@class,"iP2t7d")]'
        )

        for section in sections:
            try:
                title = section.find_element(By.XPATH, './/h2').text
                title = clean_text(title)

                items = section.find_elements(By.XPATH, './/li')

                values = {}

                for item in items:
                    try:
                        # ambil text
                        el = item.find_element(By.XPATH, './/span[@aria-label]')
                        val = el.get_attribute("aria-label")

                        if not val:
                            val = item.text

                        val = clean_text(val)

                        # ambil icon (TRUE / FALSE)
                        icon = item.find_element(By.XPATH, './/span[contains(@class,"google-symbols")]').text

                        if icon == "":
                            status = True
                        else:
                            status = False

                        if val:
                            values[val] = status

                    except:
                        continue

                if title and values:
                    about_data[title] = values

            except:
                continue

    except:
        return {}

    return about_data


def get_review_count(driver):
    review_count = 0
    text = None

    # cara 1: aria-label
    elements = driver.find_elements(By.CSS_SELECTOR, 'span[aria-label*="review"]')
    if elements:
        text = elements[0].get_attribute("aria-label")

    # cara 2: fallback "(486)"
    if not text:
        elements = driver.find_elements(By.XPATH, '//span[contains(text(),"(") and contains(text(),")")]')
        if elements:
            text = elements[0].text

    # parsing angka
    if text:
        match = re.search(r'[\d,.]+', text)
        if match:
            num = match.group().replace(",", "").replace(".", "")
            try:
                review_count = int(num)
            except:
                review_count = 0

    return review_count
# =========================
# MAIN LOOP
# =========================
while True:

    cursor.execute("SELECT * FROM places WHERE status = 0 LIMIT 5")
    places = cursor.fetchall()

    if not places:
        print("DONE - No more data")
        break

    for place in places:
        print("Scraping:", place['url'])

        try:
            driver.get(place['url'])
            time.sleep(5)

            # =========================
            # SCRAPE
            # =========================
            business_name = safe_get_text([
                '//h1[contains(@class,"DUwDvf")]'
            ])

            google_category = safe_get_text([
                '//button[contains(@class,"DkEaL")]',
                '//div[contains(@class,"fontBodyMedium")][1]'
            ])

            address = get_address()
            post_code = extract_postcode(address)

            phone = safe_get_text([
                '//button[contains(@data-item-id,"phone")]'
            ])
            phone = normalize_phone(phone, "MY")
            website = safe_get_attr([
                '//a[@data-item-id="authority"]'
            ], 'href')

            rating_text = safe_get_attr([
                '//div[@role="img"]'
            ], 'aria-label')

            rating_text = safe_get_attr([
                '//span[@role="img" and contains(@aria-label,"star")]'
            ], 'aria-label')

            opening_hours = get_opening_hours(driver)
            print("OPENING HOURS:", opening_hours)

            # =========================
            # CLEAN DATA
            # =========================
            rating = None
            if rating_text:
                match = re.search(r'(\d\.\d)', rating_text)
                if match:
                    rating = match.group(1)

            review_count = get_review_count(driver)

            lat, lng = extract_lat_long(driver.current_url)

            photos = get_photos(driver)
            print("PHOTOS:", photos)
            
            if click_about_tab():
                about = get_about()
            else:
                about = {}
            
            print("ABOUT:")
            print(json.dumps(about, indent=2, ensure_ascii=False))
            about = json.dumps(about, ensure_ascii=False)
            # =========================
            # INSERT
            # =========================
            insert_sql = """
            INSERT INTO businesses (
                uid, business_name, my_category, google_category,
                address, city_town, state_province, post_code, country,
                latitude, longitude, phone, website, opening_hours, photos, about,
                rating, review_count, url, created_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """

            cursor.execute(insert_sql, (
                generate_uid(),
                business_name,
                place['category'],
                google_category,
                address,
                place['city_town'],
                place['state_province'],
                post_code,
                "Malaysia",
                lat,
                lng,
                phone,
                website,
                opening_hours,
                photos,
                about,
                rating,
                review_count,
                place['url'],
                datetime.now()
            ))

            conn.commit()

            # =========================
            # UPDATE STATUS
            # =========================
            cursor.execute(
                "UPDATE places SET status = 1, updated_at = NOW() WHERE id = %s",
                (place['id'],)
            )
            conn.commit()

            print("SUCCESS:", business_name)

        except Exception as e:
            print("ERROR:", e)

            # tandai gagal biar tidak loop terus
            cursor.execute(
                "UPDATE places SET status = 2 WHERE id = %s",
                (place['id'],)
            )
            conn.commit()

        time.sleep(2)

# =========================
# CLEANUP
# =========================
driver.quit()
cursor.close()
conn.close()