import os
import time
import requests
import json
import base64
from typing import List

def get_proxy_config():
    proxy_url = os.environ.get("HTTPS_PROXY")
    if proxy_url:
        return {"http": proxy_url, "https": proxy_url}
    return None

async def run_deep_research(task_id: str, prompt: str, file_paths: List[str], tasks_dict: dict):
    """
    Direct REST API implementation using 'requests' to guarantee proxy usage.
    """
    t = tasks_dict[task_id]
    proxies = get_proxy_config()
    api_key = os.environ.get("GEMINI_API_KEY")
    
    try:
        t["progress"] = 10
        t["status_text"] = "PREPARING PROXY REQUEST..."
        
        # Step 1: Check proxy again for logs
        test_res = requests.get("https://ipapi.co/json/", proxies=proxies, timeout=10)
        loc = test_res.json()
        print(f"[DEBUG] Research task {task_id} using IP: {loc.get('ip')} ({loc.get('country_name')})")

        # Step 2: Handle Files
        # For simplicity in this MVP version, we will read text files and images directly.
        # Deep Research usually requires sending data. We'll send small files as inline data.
        
        t["progress"] = 30
        t["status_text"] = "READING LOCAL FILES..."
        
        inline_data = []
        for path in file_paths:
            mime_type = "application/pdf" # Default
            if path.lower().endswith(".png"): mime_type = "image/png"
            elif path.lower().endswith(".jpg") or path.lower().endswith(".jpeg"): mime_type = "image/jpeg"
            elif path.lower().endswith(".txt"): mime_type = "text/plain"
            
            with open(path, "rb") as f:
                encoded_string = base64.b64encode(f.read()).decode('utf-8')
                inline_data.append({
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": encoded_string
                    }
                })

        # Step 3: Call Gemini REST API
        t["progress"] = 60
        t["status_text"] = "SYNTHESIZING DATA (VIA REST PROXY)..."
        
        url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-pro:generateContent"
        
        payload = {
            "contents": [{
                "parts": inline_data + [{"text": prompt}]
            }],
            "generationConfig": {
                "temperature": 0.7,
                "topK": 40,
                "topP": 0.95,
                "maxOutputTokens": 4096,
            }
        }
        
        headers = {'Content-Type': 'application/json', 'x-goog-api-key': api_key}
        
        # IMPORTANT: Using the proxy confirmed to work with 'requests'
        response = requests.post(url, headers=headers, json=payload, proxies=proxies, timeout=60)
        
        if response.status_code != 200:
            raise Exception(f"Gemini API Error {response.status_code}: {response.text}")
            
        result = response.json()
        
        # Extract text from response
        try:
            report_text = result['candidates'][0]['content']['parts'][0]['text']
        except (KeyError, IndexError):
            raise Exception(f"Unexpected API response format: {json.dumps(result)}")

        # Step 4: Finalizing
        t["progress"] = 90
        t["status_text"] = "FINALIZING REPORT..."
        
        t["report_markdown"] = report_text
        t["progress"] = 100
        t["status_text"] = "RESEARCH COMPLETE"
        t["is_complete"] = True
        
    except Exception as e:
        error_msg = str(e)
        print(f"Error in research task {task_id}: {error_msg}")
        t["status_text"] = f"ERROR: {error_msg[:100]}"
        t["progress"] = 0
        t["is_complete"] = False
