import requests
from bs4 import BeautifulSoup
from database import supabase
import schedule, time

# Companies to auto-scrape prices from
COMPANIES = [
    {
        "name": "Daewoo Express",
        "url":  "https://www.daewooexpress.com",
        "id":   "DAEWOO_ID_HERE"
    },
]

def scrape_daewoo_prices():
    """Scrape Daewoo bus prices"""
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        res     = requests.get("https://www.daewooexpress.com", headers=headers, timeout=10)
        soup    = BeautifulSoup(res.text, "html.parser")
        # Parse prices — update when you inspect their HTML
        print("Daewoo prices scraped successfully")
    except Exception as e:
        print("Scrape error:", e)

def update_all_prices():
    print("Updating all transport prices...")
    scrape_daewoo_prices()
    print("Done!")

# Run every hour
schedule.every(1).hours.do(update_all_prices)

if __name__ == "__main__":
    update_all_prices()
    while True:
        schedule.run_pending()
        time.sleep(60)
