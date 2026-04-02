from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

import mysql.connector
import time

# ======================
# DB CONFIG
# ======================
db = mysql.connector.connect(
    host="localhost",
    user="root",
    password="damarsoleh",
    database="my_business"
)

cursor = db.cursor(dictionary=True)

# ======================
# SELENIUM SETUP
# ======================
options = webdriver.ChromeOptions()
options.add_argument("--start-maximized")

driver = webdriver.Chrome(options=options)
wait = WebDriverWait(driver, 10)

# ======================
# FUNCTION: SCRAPE URLS
# ======================
def scrape_maps(query_text):
    driver.get("https://www.google.com/maps?hl=en")

    # input search
    search_box = wait.until(
        EC.presence_of_element_located((By.XPATH, '//*[@id="ucc-1"]'))
    )
    search_box.clear()
    search_box.send_keys(query_text)
    search_box.send_keys(Keys.ENTER)

    # tunggu hasil
    results_panel = wait.until(
        EC.presence_of_element_located((By.XPATH, '//div[@role="feed"]'))
    )

    time.sleep(2)

    # scroll sampai habis
    last_height = driver.execute_script(
        "return arguments[0].scrollHeight", results_panel
    )

    while True:
        driver.execute_script(
            "arguments[0].scrollTop = arguments[0].scrollHeight",
            results_panel
        )

        time.sleep(2)

        new_height = driver.execute_script(
            "return arguments[0].scrollHeight", results_panel
        )

        if new_height == last_height:
            break

        last_height = new_height

    # ambil semua link
    elements = driver.find_elements(By.XPATH, '//a[contains(@href,"/maps/place/")]')

    urls = []
    for el in elements:
        href = el.get_attribute("href")
        if href and href not in urls:
            urls.append(href)

    return urls


# ======================
# MAIN LOOP
# ======================
while True:
    # ambil 1 query pending
    cursor.execute("""
        SELECT * FROM query 
        WHERE status = 0 
        ORDER BY id ASC 
        LIMIT 1
    """)
    row = cursor.fetchone()

    if not row:
        print("✅ Semua query sudah selesai")
        break

    q_id = row['id']
    q_text = row['query']
    category = row['category']
    city = row['city_town']
    state = row['state_province']

    print(f"\n🔍 Scraping: {q_text}")

    try:
        urls = scrape_maps(q_text)

        print(f"➡️ Dapat {len(urls)} URL")

        # insert ke table places
        for url in urls:
            try:
                cursor.execute("""
                    INSERT IGNORE INTO places 
                    (url, category, city_town, state_province, created_at)
                    VALUES (%s, %s, %s, %s, NOW())
                """, (url, category, city, state))

            except Exception as e:
                print("Insert error:", e)

        db.commit()

        # update status query
        cursor.execute("""
            UPDATE query 
            SET status = 1 
            WHERE id = %s
        """, (q_id,))
        db.commit()

        print("✅ Selesai & status updated")

    except Exception as e:
        print("❌ Error scraping:", e)
        # update status query
        cursor.execute("""
            UPDATE query 
            SET status = 2 
            WHERE id = %s
        """, (q_id,))
        db.commit()

    time.sleep(3)  # anti block

# ======================
# CLEANUP
# ======================
driver.quit()
cursor.close()
db.close()