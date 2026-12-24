import requests
import pandas as pd
import json
from io import StringIO
from bs4 import BeautifulSoup
from datetime import datetime, timedelta

# -----------------------------
# API DETAILS (User-Provided)
# -----------------------------
API_URL = "https://api.example.com/http/Exchange_Update_INV"
API_USERNAME = "sb-8b4e8927-1752-44cf-9f8f-4bca0f91c8b5!b8388|it-rt-cpi-dev-acmegroup!b80"
API_PASSWORD = "73ae47a1-b2d8-4c38-a625-a550bf329125$NR1R1tQcNINsKaryMbJqRueEF4Vf-4K3KAPBi6f_8dw="

# -----------------------------
# SHARED DATA + HEADERS
# -----------------------------
CURRENCY_URLS = {
    "USD": "https://api.example.com/currencies/usd-inr-historical-data",
    "GBP": "https://api.example.com/currencies/gbp-inr-historical-data",
    "EUR": "https://api.example.com/currencies/eur-inr-historical-data",
    "JPY": "https://api.example.com/currencies/jpy-inr-historical-data",
    "CHF": "https://api.example.com/currencies/chf-inr-historical-data",
    "AUD": "https://api.example.com/currencies/aud-inr-historical-data",
    "HKD": "https://api.example.com/currencies/hkd-inr-historical-data",
    "SGD": "https://api.example.com/currencies/sgd-inr-historical-data",
    "CAD": "https://api.example.com/currencies/cad-inr-historical-data"
}

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept-Language": "en-US,en;q=0.9"
}


# ============================================================
# ------------------------ CODE 1 (Scraping/Payload Building) -----------------------------
# ============================================================

def extract_t1_rate(url):
    """
    Scrape T-1 (second row) rate. The original logic is used with a minor fix 
    to robustly identify the DataFrame.
    """
    response = requests.get(url, headers=HEADERS)
    response.raise_for_status()

    # Use BS4 to find the correct historical table for robustness (prevents pandas warning)
    soup = BeautifulSoup(response.text, "html.parser")
    table_html = soup.find('table', {'class': 'freeze-column-editor-table'})
    
    if table_html is None:
         # Fallback to original method if class-specific table not found
         tables = pd.read_html(StringIO(response.text))
         df = None
         for t in tables:
             if any(col in t.columns for col in ["Price", "Close"]):
                 df = t
                 break
    else:
        # Read the specific table HTML into a DataFrame
        tables = pd.read_html(StringIO(str(table_html)))
        df = tables[0] if tables else None
    
    if df is None:
        raise Exception("Could not find Price/Close table on page")

    price_col = "Price" if "Price" in df.columns else "Close"
    
    if len(df) < 2:
         raise Exception(f"Found table but less than 2 rows for T-1 data.")
         
    # T-1 data is the second row (index 1)
    t1_value = df.iloc[1][price_col]

    # Clean up the rate (remove comma, convert to float, then back to string)
    return str(float(str(t1_value).replace(",", "")))


def build_payload():
    """Builds the final list of dictionaries for the API call."""
    payload = []
    
    # Determine the T-1 date for the VALID_TO field
    payload_date = (datetime.now() - timedelta(days=1)).strftime("%Y%m%d")

    for curr, url in CURRENCY_URLS.items():
        try:
            rate = extract_t1_rate(url)
            # JPY uses a factor of 100
            from_factor = "100" if curr == "JPY" else "1"

            payload.append({
                "Pair": f"{curr}-INR",
                "FROM_CURR": curr,
                "TO_CURR": "INR", 
                "EXCH_RATE": rate,
                "FROM_FACTOR": from_factor,
                "TO_FACTOR": "1", 
                "VALID_TO": payload_date, 
            })
        except Exception as e:
            print(f"ERROR: Failed to get rate for {curr}: {e}")
            continue

    return payload


# ============================================================
# ------------------------ API POST FUNCTION -----------------------------
# ============================================================

def post_to_cpi_api(payload):
    """
    Sends the generated payload to the CPI API endpoint using Basic Authentication.
    """
    print(f"\n--- Attempting to post {len(payload)} rates to CPI API ---")
    
    # The API expects a JSON body
    data_to_send = json.dumps(payload)
    
    # Set headers for JSON content
    api_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    
    try:
        response = requests.post(
            API_URL,
            data=data_to_send,
            # Use Basic Auth with the provided username and password
            auth=(API_USERNAME, API_PASSWORD),
            headers=api_headers
        )
        
        # Raise an exception for 4xx or 5xx status codes
        response.raise_for_status() 
        
        print(f"\n✅ API Call Successful! Status Code: {response.status_code}")
        print("API Response Body:")
        
        # Try to pretty-print JSON response, otherwise print text
        try:
            print(json.dumps(response.json(), indent=4))
        except json.JSONDecodeError:
            print(response.text)
            
    except requests.exceptions.HTTPError as errh:
        print(f"\n❌ HTTP Error: {errh}")
        print(f"Response Body: {response.text}")
    except requests.exceptions.RequestException as err:
        print(f"\n❌ An unexpected connection error occurred: {err}")


# ============================================================
# ------------------------ CODE 2 (Legacy/Unused Code) -----------------------------
# ============================================================
# NOTE: This section is kept for completeness but its output is NOT posted to the API.

def parse_date(date_str):
    return datetime.strptime(date_str, "%b %d, %Y").date()


def get_t_minus_1(currency):
    url = CURRENCY_URLS[currency] + "?sort_col=date&sort_ord=DESC"
    response = requests.get(url, headers=HEADERS)

    soup = BeautifulSoup(response.text, "html.parser")
    rows = soup.select("tbody tr")

    if not rows:
        return {"error": "No table rows found"}

    for day_offset in range(1, 10):
        target_date = datetime.today().date() - timedelta(days=day_offset)

        for tr in rows:
            tds = tr.find_all("td")
            if len(tds) < 7:
                continue

            date_text = tds[0].text.strip()

            try:
                row_date = parse_date(date_text)
            except:
                continue

            if row_date == target_date:
                return {
                    "Currency": currency,
                    "Date": date_text,
                    "Price": tds[1].text.strip(),
                    "Open": tds[2].text.strip(),
                    "High": tds[3].text.strip(),
                    "Low": tds[4].text.strip(),
                    "Vol": tds[5].text.strip(),
                    "Change %": tds[6].text.strip()
                }

    return {"error": f"No T-1 data found for last 10 days for {currency}"}


# ============================================================
# ------------------------ MAIN EXECUTION ------------------------
# ============================================================

if __name__ == "__main__":
    
    # 1. Build the payload of exchange rates (from Code 1 logic)
    payload_rates = build_payload()
    
    if payload_rates:
        print("\n--- Generated API Payload ---")
        print(json.dumps(payload_rates, indent=4))
        print("-----------------------------")
        
        # 2. POST the data to the CPI API
        post_to_cpi_api(payload_rates)
        
    else:
        print("\n⚠️ Payload is empty. No data to send to the API.")