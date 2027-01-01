import os
import requests
from dotenv import load_dotenv

load_dotenv(override=True)
model = os.getenv("HOSTED_MODEL")
response = requests.post(
    os.getenv("HOSTED_BASE_URL").rstrip("/") + "/chat/completions",
    headers={"Authorization": "Bearer " + os.getenv("HOSTED_API_KEY")},
    json={"model": model, "messages": [{"role": "user", "content": "Say hello"}]},
    timeout=60,
)
print(model, response.status_code)
print(response.text[:800])