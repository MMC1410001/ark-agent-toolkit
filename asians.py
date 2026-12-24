from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import time
import json 

# --- Setup ---
chrome_options = Options()
chrome_options.add_argument("--headless")
chrome_options.add_argument("--disable-gpu")
chrome_options.add_argument("--window-size=1920,1080")
chrome_options.add_argument("--log-level=3") 

service = Service(ChromeDriverManager().install())
driver = webdriver.Chrome(service=service, options=chrome_options)

PIN_CODE = "110002" # Replace with your target PIN
URL = f"https://api.example.com/store-locator.html?q={PIN_CODE}"

print(f"Starting scrape for PIN code: {PIN_CODE}...")
driver.get(URL)

# Wait for the main store container to load initially
try:
    WebDriverWait(driver, 20).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "div.storedetails-revamp-wraper"))
    )
    print("Initial page structure loaded successfully.")
except Exception as e:
    print(f"Failed to load initial page structure. Exiting. Error: {e}")
    driver.quit()
    exit()

# --- Load All Stores by Clicking 'Load More' via JavaScript ---
LOAD_MORE_BUTTON_SELECTOR = "div.load-more-cta a.animated-arrow-button"
STORE_CARD_SELECTOR = "div.store-revamp-card"
MAX_CLICKS = 10 

print("\nExecuting 'Load More' clicks to reveal all stores...")
# Use a counter to track the expected number of clicks (25 stores = 4 or 5 clicks)
required_clicks = (25 - 5) / 5  # Example: 4 clicks if they load 5 at a time
success_clicks = 0

for attempt in range(MAX_CLICKS):
    try:
        # 1. Get current count of ALL store cards (visible + hidden)
        initial_count = len(driver.find_elements(By.CSS_SELECTOR, STORE_CARD_SELECTOR))
        
        # 2. Wait until the 'Load more' button is present and clickable
        load_more_button = WebDriverWait(driver, 5).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, LOAD_MORE_BUTTON_SELECTOR))
        )
        
        # 3. CRITICAL: Use JavaScript to click the button
        driver.execute_script("arguments[0].click();", load_more_button)
        
        # 4. Wait for the total count of store cards to increase 
        WebDriverWait(driver, 10).until(
            lambda driver: len(driver.find_elements(By.CSS_SELECTOR, STORE_CARD_SELECTOR)) > initial_count
        )
        
        current_count = len(driver.find_elements(By.CSS_SELECTOR, STORE_CARD_SELECTOR))
        success_clicks += 1
        print(f"Clicked 'Load More' (Attempt {attempt+1}). Total cards on page: {current_count}")
        
        # 5. AGGRESSIVE FIX: Explicit wait for visual rendering
        time.sleep(2) 

    except Exception:
        # Check if the button is truly gone or if we just timed out on the click/wait
        try:
            # Attempt to find the button *without* waiting. If it fails, the process is done.
            driver.find_element(By.CSS_SELECTOR, LOAD_MORE_BUTTON_SELECTOR)
            # If we reach here, the button is present, but the wait failed. Try clicking it again 
            # or increase the MAX_CLICKS limit if necessary.
            print("Button found, but click/wait failed. Retrying in the next loop.")
            time.sleep(2)
            continue
        except:
            # Button is truly gone - all stores are loaded
            print("All stores loaded (Load More button disappeared). Stopping click loop.")
            break

# --- Scraping Logic ---

# Fetch ALL store cards that are now visible
VISIBLE_STORE_CARD_XPATH = "//div[contains(@class, 'store-revamp-card') and not(contains(@style, 'display: none'))]"
store_cards = driver.find_elements(By.XPATH, VISIBLE_STORE_CARD_XPATH)

print(f"\nTotal VISIBLE stores found for scraping: {len(store_cards)}")
stores = []

for i, card in enumerate(store_cards):
    store_data = {}
    
    # --- Click to expand store details for products via JS ---
    try:
        details_title = card.find_element(By.CSS_SELECTOR, "p.store-details-title")
        driver.execute_script("arguments[0].scrollIntoView();", details_title)
        driver.execute_script("arguments[0].click();", details_title) 
        time.sleep(0.3) 
    except:
        pass 

    try:
        # 1. Name and Category
        store_data["name"] = card.find_element(By.CSS_SELECTOR, "h4.store-owner").text.strip()
        store_data["category"] = card.find_element(By.CSS_SELECTOR, "button.store-category").text.strip()
        
        # 2. Address, Phone, Time, Maps Link
        address_element = card.find_element(By.CSS_SELECTOR, "p.shop-detail")
        store_data["address"] = address_element.text.replace("call-button", "").strip() 
        
        try:
            phone_elem = card.find_element(By.CSS_SELECTOR, "p.store-ph")
            store_data["phone"] = phone_elem.text.replace("Phone:", "").replace("call-button", "").strip()
        except:
            store_data["phone"] = "N/A"
            
        try:
            time_wrapper = card.find_element(By.CSS_SELECTOR, "div.store-time p.wraper")
            store_data["open_close"] = time_wrapper.text.strip().replace('\n', ' ')
        except:
            store_data["open_close"] = "N/A"

        try:
            store_data["maps_link"] = card.find_element(By.CSS_SELECTOR, "a.storeLocation").get_attribute("href")
        except:
            store_data["maps_link"] = "N/A"
            
        # 3. Products
        product_list = [
            li.text.strip()
            for li in card.find_elements(By.CSS_SELECTOR, "ul.store-product li")
            if li.text.strip()
        ]
        store_data["products"] = ", ".join(product_list)
        
        stores.append(store_data)
    
    except Exception as e:
        print(f"Error scraping store card index {i}: {e}. Skipping this card.")
        stores.append({'name': f'SCRAPE_ERROR_INDEX_{i}', 'details': 'ERROR'})
        continue

# --- Cleanup ---
driver.quit()

# --- Output ---
print("\n--- Final Scraped Store Data (JSON Output) ---")
print(f"Found a total of {len(stores)} stores.")
print(json.dumps(stores, indent=4))