import sys, requests

brand = "mcdonalds"
headers = {"User-Agent": "LogoSearchBot/1.0"}

# Step 1: Clearbit autocomplete
r = requests.get(f"https://autocomplete.clearbit.com/v1/companies/suggest?query={brand}", timeout=8, headers=headers)
data = r.json()
print("Clearbit autocomplete result:", data[:2] if data else "[]")

if data:
    name = data[0].get("name", brand)
    domain = data[0].get("domain", "")
    print(f"\nCorrected name : {name}")
    print(f"Domain         : {domain}")

    # Step 2: Check Clearbit logo URL
    logo_url = f"https://logo.clearbit.com/{domain}"
    r2 = requests.head(logo_url, timeout=6, headers=headers)
    print(f"\nReference logo URL : {logo_url}")
    print(f"HTTP status        : {r2.status_code}")
    print(f"Valid reference?   : {'YES ✓' if r2.status_code == 200 else 'NO ✗'}")
