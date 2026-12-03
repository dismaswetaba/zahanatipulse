"""Run this once to find out whether your Gemini key works:  python3 check_ai.py"""
import json
import os
import urllib.error
import urllib.request
 
from dotenv import load_dotenv
 
from app.dashboard.ai import DEFAULT_MODEL
 
load_dotenv()
 
BASE = "https://generativelanguage.googleapis.com/v1beta"
key = os.getenv("GEMINI_API_KEY")
 
if not key:
    print("GEMINI_API_KEY is empty in your .env file. Paste your key after the = sign.")
    raise SystemExit(1)
 
 
def call(url, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method="POST" if body is not None else "GET",
        headers={"content-type": "application/json", "x-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            detail = json.loads(error.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        return error.code, detail
    except OSError as error:
        return None, type(error).__name__
 
 
print("Step 1: asking Google which models your key can use...")
status, data = call(f"{BASE}/models?pageSize=100")
if status != 200:
    print(f"  Failed. Status: {status}. Message: {data}")
    print("  400 = the key is wrong. 403 = the project is blocked or needs age verification.")
    print("  None = no internet.")
    raise SystemExit(1)
 
names = [
    m["name"].replace("models/", "")
    for m in data.get("models", [])
    if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]
]
print("  Flash models that can write text:")
for name in names[:15]:
    print("   -", name)
 
model = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL
print(f"\nStep 2: asking the model '{model}' a test question...")
status, data = call(
    f"{BASE}/models/{model}:generateContent",
    {
        "contents": [{"parts": [{"text": "Reply with the single word OK."}]}],
        "generationConfig": {"maxOutputTokens": 1024},
    },
)
 
if status == 200:
    candidate = (data.get("candidates") or [{}])[0]
    parts = candidate.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts).strip()
    print(f"  Answer: {text!r}   (finish reason: {candidate.get('finishReason')})")
    print("  SUCCESS. The AI works." if text else "  The model answered with no text. Try another model from the list.")
else:
    print(f"  Failed. Status: {status}. Message: {data}")
    print("  404 = this model name is wrong for your key. Copy one from the list above into GEMINI_MODEL in .env.")
    print("  429 = too many requests. Wait a minute and try again.")
