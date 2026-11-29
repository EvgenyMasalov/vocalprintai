import os
import requests
import json
import re
from pathlib import Path
from typing import Optional, Dict, Any
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / ".env")

# Настройки API
API_BASE_URL = "https://polza.ai/api/v1"
POLZA_API_KEY = os.getenv("POLZA_API_KEY")

async def get_track_metadata(artist: str, track: str) -> Dict[str, Any]:
    """
    Запрашивает темп (BPM) и тональность (Key) через API-прокси.
    """
    if not POLZA_API_KEY:
        print("[AI Metadata] POLZA_API_KEY не установлен")
        return {"bpm": None, "key": None}

    headers = {
        "Authorization": f"Bearer {POLZA_API_KEY}",
        "Content-Type": "application/json"
    }
    
    url = f"{API_BASE_URL}/chat/completions"
    
    prompt = (
        f"Ты — музыкальный эксперт. Твоя задача: найти тональность (Key) и темп (BPM) "
        f"для оригинальной версии трека '{artist} - {track}'.\n"
        f"- BPM должен быть числом (integer или float).\n"
        f"- Key должен быть строкой (например, 'C Major', 'D# Minor').\n"
        f"- Если информация не найдена, верни JSON: {{\"bpm\": null, \"key\": null}}.\n"
        f"- Твой ответ должен содержать ТОЛЬКО JSON-объект без пояснительного текста."
    )

    payload = {
        "model": "perplexity/sonar-pro-search",
        "messages": [{"role": "user", "content": prompt}]
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        if response.status_code == 200:
            content = response.json()['choices'][0]['message']['content']
            json_match = re.search(r'\{.*\}', content)
            if json_match:
                return json.loads(json_match.group(0))
    except Exception as e:
        print(f"[AI Metadata] Ошибка запроса к API: {e}")
        
    return {"bpm": None, "key": None}
