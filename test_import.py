import sys
sys.path.append("backend")
try:
    import app
    print("app.py imported successfully!")
except Exception as e:
    import traceback
    traceback.print_exc()
