import os
import requests
import json
import base64

API_URL = "http://127.0.0.1:5000/verify_upload"

# This script picks a sample image from the LogoDet-3K dataset and runs it through the verify_upload API
# to test the CV accuracy pipeline directly.

def test_dataset_image(brand_query="BMW", custom_img_path=None):
    print(f"==============================================")
    print(f" 🔍 RUNNING VERIFICATION TEST FOR: {brand_query}")
    print(f"==============================================\n")
    
    if custom_img_path:
        if not os.path.exists(custom_img_path):
            print(f"Error: Uploaded image not found at {custom_img_path}")
            return
        found_img_path = custom_img_path
        brand_folder_name = "User Uploaded Image"
    else:
        # Let's find an image in the LogoDet-3K dataset
        dataset_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "LogoDet-3K"))
        if not os.path.exists(dataset_dir):
            print(f"Error: Dataset directory {dataset_dir} not found.")
            return
            
        found_img_path = None
        brand_folder_name = None
        
        for category in os.listdir(dataset_dir):
            cat_path = os.path.join(dataset_dir, category)
            if not os.path.isdir(cat_path): continue
            
            for folder in os.listdir(cat_path):
                if brand_query.lower() in folder.lower():
                    brand_path = os.path.join(cat_path, folder)
                    images = [f for f in os.listdir(brand_path) if f.lower().endswith(('.jpg', '.png'))]
                    if images:
                        found_img_path = os.path.join(brand_path, images[0])
                        brand_folder_name = folder
                        break
            if found_img_path: break
            
        if not found_img_path:
            print(f"No dataset images found for brand '{brand_query}'.")
            return
            
    print(f"[*] Testing image: {found_img_path}")
    print(f"[*] Testing against /verify_upload endpoint...\n")
    
    try:
        with open(found_img_path, 'rb') as f:
            files = {'image': (os.path.basename(found_img_path), f, 'image/jpeg')}
            data = {'brand': brand_query}
            
            response = requests.post(API_URL, files=files, data=data)
            
            if response.status_code == 200:
                res = response.json()
                print("✅ API REQUEST SUCCESSFUL\n")
                print(f"Results for {brand_folder_name}:")
                print(f"----------------------------------------")
                print(f"Match Result:       {'YES ✓' if res.get('is_match') else 'NO ✗'}")
                print(f"Overall Confidence: {res.get('confidence', 0):.2f}")
                print(f"Reference Logo URL: {res.get('reference_logo_url')}")
                
                details = res.get('match_details', {})
                print("\nCV Pipeline Breakdown:")
                print(f"  - SIFT Keypoints Match:   {details.get('sift_score', 0)}")
                print(f"  - Template Edge Match:    {details.get('template_score', 0)}")
                print(f"  - Shape (Hu Moments):     {details.get('shape_score', 0)}")
                print(f"  - Color Cluster Match:    {details.get('color_score', 0)}")
                print(f"  - OCR Text Match:         {details.get('ocr_score', 0)}")
                
                # Verify visualization is returned
                if res.get('visualization'):
                    print(f"\n📸 Feature Visualization Generated: YES (base64 length: {len(res.get('visualization'))})")
                if res.get('canny_visualization'):
                    print(f"📸 Canny Visualization Generated: YES (base64 length: {len(res.get('canny_visualization'))})")
                    
            else:
                print(f"❌ API REQUEST FAILED: Status code {response.status_code}")
                print(response.text)
    except requests.exceptions.ConnectionError:
        print("❌ ERROR: Connection Refused.")
        print("Please ensure the Flask backend server is running on http://127.0.0.1:5000 before executing this test.")
        
if __name__ == "__main__":
    import sys
    brand = sys.argv[1] if len(sys.argv) > 1 else "BMW"
    img_path = sys.argv[2] if len(sys.argv) > 2 else None
    test_dataset_image(brand, img_path)
