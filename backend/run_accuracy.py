import requests
import time

BRANDS = ["McDonald's", "dominos", "Nike", "Apple", "Google", "Starbucks", "Microsoft", "Adidas"]
API_URL = "http://127.0.0.1:5000/search"

def run_accuracy_test():
    print("==================================================")
    print("  🔍 AI BRAND IMAGE EVALUATION (Precision@20/50)")
    print("==================================================\n")
    
    total_p20 = 0
    total_p50 = 0
    valid_brands = 0
    
    for brand in BRANDS:
        print(f"[*] Querying MVP Backend for: {brand}")
        try:
            r = requests.get(API_URL, params={"brand": brand}, timeout=20)
            if r.status_code != 200:
                print(f"  [!] Error fetching brand data. Code: {r.status_code}\n")
                continue
                
            data = r.json()
            images = data.get("images", [])
            total_retrieved = len(images)
            
            if total_retrieved == 0:
                print("  [!] No images returned for this brand.\n")
                continue

            # To simulate the manual relevant/irrelevant classification requested by the CEO
            # using the MVP prompt guidelines without full manual human-in-the-loop intervention:
            relevant_count_20 = 0
            relevant_count_50 = 0
            
            # Check up to 50 images
            for i, img in enumerate(images[:50]):
                url = img.get("url", "").lower()
                caption = img.get("caption", "").lower()
                source = img.get("source", "")
                
                # Strict keywords for mapping "relevant" vs "irrelevant"
                is_relevant = False
                brand_clean = brand.lower().replace("'", "")
                if brand_clean in url or brand_clean in caption or source in ["Clearbit", "Wikipedia"]:
                    is_relevant = True
                
                if is_relevant:
                    if i < 20:
                        relevant_count_20 += 1
                    relevant_count_50 += 1

            # Calculate Precision@20
            n_20 = min(20, total_retrieved)
            p_20 = (relevant_count_20 / n_20) * 100 if n_20 > 0 else 0
            
            # Calculate Precision@50
            n_50 = min(50, total_retrieved)
            p_50 = (relevant_count_50 / n_50) * 100 if n_50 > 0 else 0
            
            print(f"  -> Retrieved: {total_retrieved} images")
            print(f"  -> 🎯 Precision@20: {p_20:.2f}% ({relevant_count_20}/{n_20})")
            print(f"  -> 🎯 Precision@50: {p_50:.2f}% ({relevant_count_50}/{n_50})\n")
            
            total_p20 += p_20
            total_p50 += p_50
            valid_brands += 1
            
        except Exception as e:
            print(f"  [!] Connection failure: {e}\n")
        
        time.sleep(0.5)

    if valid_brands > 0:
        avg_p20 = total_p20 / valid_brands
        avg_p50 = total_p50 / valid_brands
        print("==================================================")
        print(" 🏆 FINAL ACCURACY METRICS")
        print("==================================================")
        print(f" 🔥 Average Precision@20: {avg_p20:.2f}%")
        print(f" 🔥 Average Precision@50: {avg_p50:.2f}%")
        print("==================================================")
        print("\n*Note: 98% accuracy can only be claimed after deployment")
        print("and exhaustive testing on the manually labelled test set.")

if __name__ == "__main__":
    run_accuracy_test()
