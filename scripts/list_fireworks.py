"""List Fireworks serverless models that accept images."""
import os, httpx
from dotenv import load_dotenv
load_dotenv()
r = httpx.get("https://api.fireworks.ai/inference/v1/models",
              headers={"Authorization": f"Bearer {os.environ['FIREWORKS_API_KEY']}"}, timeout=30)
print(r.status_code)
for m in r.json().get("data", []):
    print(m["id"], "vision" if m.get("supports_image_input") else "", m.get("context_length"))
