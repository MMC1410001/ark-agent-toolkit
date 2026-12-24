from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import time
import json
import csv

# ================= READ PINCODES =================
CSV_PATH = "/Users/arkpa/Downloads/All India Pincode List.csv"
OUTPUT_TXT_PATH = "/Users/arkpa/Downloads/rival_paints_stores.txt"


pincodes = []
with open(CSV_PATH, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        pincodes.append(row["pincode"].strip())

print(f"Total pincodes loaded: {len(pincodes)}")

# ================= CHROME OPTIONS =================
chrome_options = Options()
chrome_options.add_argument("--headless")
chrome_options.add_argument("--disable-gpu")
chrome_options.add_argument("--window-size=1920,1080")
chrome_options.add_argument("--log-level=3")
chrome_options.add_argument("--blink-settings=imagesEnabled=false")

all_results = {}

# ================= PINCODE LOOP =================
for PIN_CODE in pincodes:
    print(f"\nStarting scrape for PIN code: {PIN_CODE}")

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)

    URL = f"https://api.example.com/store-locator.html?q={PIN_CODE}"
    driver.get(URL)

    try:
        WebDriverWait(driver, 20).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "div.storedetails-revamp-wraper"))
        )
    except Exception as e:
        print(f"Failed to load for {PIN_CODE}: {e}")
        driver.quit()
        continue

    # ✅ FORCE JS + REACT HYDRATION
    time.sleep(2.5)
    driver.execute_script("return document.readyState;")
    time.sleep(1)

    # ================= LOAD MORE (BULLETPROOF) =================
    LOAD_MORE_BUTTON_SELECTOR = "div.load-more-cta a.animated-arrow-button"
    STORE_CARD_SELECTOR = "div.store-revamp-card"
    MAX_CLICKS = 10

    stable_rounds = 0
    last_count = 0

    for _ in range(MAX_CLICKS):
        try:
            load_more_button = WebDriverWait(driver, 5).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, LOAD_MORE_BUTTON_SELECTOR))
            )

            driver.execute_script("arguments[0].click();", load_more_button)
            time.sleep(1.5)  # ✅ human-like delay

            current_count = len(driver.find_elements(By.CSS_SELECTOR, STORE_CARD_SELECTOR))

            if current_count == last_count:
                stable_rounds += 1
            else:
                stable_rounds = 0

            last_count = current_count

            if stable_rounds >= 2:
                break

        except:
            break

    # ========= FORCE REVEAL HIDDEN CARDS =========
    driver.execute_script("""
        var cards = document.querySelectorAll('.store-revamp-card');
        cards.forEach(c => c.style.display = 'block');
    """)
    time.sleep(0.5)

    # ================= SCRAPING =================
    VISIBLE_STORE_CARD_XPATH = "//div[contains(@class, 'store-revamp-card') and not(contains(@style, 'display: none'))]"
    store_cards = driver.find_elements(By.XPATH, VISIBLE_STORE_CARD_XPATH)

    print(f"Total VISIBLE stores found: {len(store_cards)}")

    stores = []

    for i, card in enumerate(store_cards):
        store_data = {}

        try:
            details_title = card.find_element(By.CSS_SELECTOR, "p.store-details-title")
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", details_title)
            driver.execute_script("arguments[0].click();", details_title)
        except:
            pass

        try:
            store_data["name"] = card.find_element(By.CSS_SELECTOR, "h4.store-owner").text.strip()
            store_data["category"] = card.find_element(By.CSS_SELECTOR, "button.store-category").text.strip()

            address_element = card.find_element(By.CSS_SELECTOR, "p.shop-detail")
            store_data["address"] = address_element.text.replace("call-button", "").strip()

            try:
                phone_elem = card.find_element(By.CSS_SELECTOR, "p.store-ph")
                store_data["phone"] = phone_elem.text.replace("Phone:", "").replace("call-button", "").strip()
            except:
                store_data["phone"] = "N/A"

            try:
                time_wrapper = card.find_element(By.CSS_SELECTOR, "div.store-time p.wraper")
                store_data["open_close"] = time_wrapper.text.replace("\n", " ")
            except:
                store_data["open_close"] = "N/A"

            try:
                store_data["maps_link"] = card.find_element(By.CSS_SELECTOR, "a.storeLocation").get_attribute("href")
            except:
                store_data["maps_link"] = "N/A"

            product_list = [
                li.text.strip()
                for li in card.find_elements(By.CSS_SELECTOR, "ul.store-product li")
                if li.text.strip()
            ]
            store_data["products"] = ", ".join(product_list)

            stores.append(store_data)

        except Exception as e:
            print(f"Error scraping card {i} for {PIN_CODE}: {e}")

    all_results[PIN_CODE] = stores
    driver.quit()

    time.sleep(0.3)  # ✅ anti-bot safe

# ================= OUTPUT =================
print("\n--- WRITING OUTPUT TO FILE ---")

with open(OUTPUT_TXT_PATH, "w", encoding="utf-8") as f:
    json.dump(all_results, f, indent=4, ensure_ascii=False)

print(f"✅ Data successfully saved to {OUTPUT_TXT_PATH}")

