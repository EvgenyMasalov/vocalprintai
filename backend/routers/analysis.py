import os
import re
import shutil
import tempfile
import asyncio
import json
from datetime import datetime
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update
from pydantic import BaseModel

from database import get_db
from models import User
from schemas import SaveResultIn
from dependencies import get_current_user
from error_utils import log_server_error

from utils import parse_artist_name, detect_feat_collaboration
from services.audio_service import run_analysis_pipeline

router = APIRouter(tags=["Analysis"])

ALLOWED = {"music.yandex.ru", "open.spotify.com", "soundcloud.com"}


def assert_safe_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED:
        raise HTTPException(status_code=400, detail="Unsupported source URL")


try:
    from music_parser import MusicMetadataParser
    MUSIC_PARSER_AVAILABLE = True
except Exception as e:
    MUSIC_PARSER_AVAILABLE = False
    print(f"[Warning] MusicMetadataParser initialization failed: {e}")

@router.post("/analyze")
async def analyze_audio(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    force_feat: bool = Form(False)
):
    try:
        if not file.filename:
            raise HTTPException(status_code=400, detail="No filename provided")
            
        file.file.seek(0, os.SEEK_END)
        size = file.file.tell()
        file.file.seek(0)
        
        if size == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")

        loop = asyncio.get_event_loop()
        with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as tmp:
            await loop.run_in_executor(None, shutil.copyfileobj, file.file, tmp)
            tmp_path = tmp.name

        artist = file.filename.split('-')[0].strip() if '-' in file.filename else "Unknown"
        track = file.filename.split('-')[1].split('.')[0].strip() if '-' in file.filename else file.filename
        
        feat_info = detect_feat_collaboration(track, artist)
        is_collaboration = feat_info["is_feat"] or force_feat

        return await run_analysis_pipeline(
            wav_path=tmp_path,
            artist=artist,
            track_title=track,
            is_collaboration=is_collaboration,
            feat_info=feat_info,
            background_tasks=background_tasks,
            temp_files=[tmp_path],
            force_feat=force_feat
        )
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        log_server_error("analysis.analyze", e)
        raise HTTPException(status_code=500, detail="Internal error")

class AnalyzeUrlRequest(BaseModel):
    url: str
    force_feat: bool = False

@router.post("/analyze_url")
async def analyze_url(req: AnalyzeUrlRequest, background_tasks: BackgroundTasks):
    from yandex_analyzer.yandex_client import YandexMusicClient
    from yandex_analyzer.downloader import AudioDownloader
    from yandex_analyzer.converter import AudioConverter
    
    url = req.url
    assert_safe_url(url)

    yandex_client = YandexMusicClient()
    downloader = AudioDownloader()
    converter = AudioConverter(ffmpeg_path=r"C:\ffmpeg-8.1-full_build\bin\ffmpeg.exe")
    
    artist, track_title = None, None
    if "music.yandex" in url:
        artist, track_title = yandex_client.parse_url(url)
    
    if not artist or not track_title:
        if MUSIC_PARSER_AVAILABLE:
            parser = MusicMetadataParser()
            artist, track_title = parser.get_metadata(url)

    if not (artist and track_title):
        raise HTTPException(status_code=400, detail="Could not extract track info from URL")

    feat_info = detect_feat_collaboration(track_title, artist)
    is_collaboration = feat_info["is_feat"] or req.force_feat
    
    download_path = None
    wav_path = None

    try:
        parsed = parse_artist_name(artist)
        download_path = downloader.download_by_search(parsed["search_query"], track_title)
        if not download_path:
            raise HTTPException(status_code=404, detail="Failed to download audio")

        wav_path = await converter.convert_to_wav(download_path)
        if not wav_path:
            raise HTTPException(status_code=500, detail="Failed to convert audio")

        return await run_analysis_pipeline(
            wav_path=wav_path,
            artist=artist,
            track_title=track_title,
            is_collaboration=is_collaboration,
            feat_info=feat_info,
            background_tasks=background_tasks,
            temp_files=[download_path, wav_path],
            force_feat=req.force_feat
        )
    except Exception as e:
        if download_path and os.path.exists(download_path): os.remove(download_path)
        if wav_path and os.path.exists(wav_path): os.remove(wav_path)
        if isinstance(e, HTTPException): raise e
        log_server_error("analysis.analyze_url", e)
        raise HTTPException(status_code=500, detail="Internal error")

@router.post("/save_result")
async def save_result(
    body: SaveResultIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        results_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'results')
        if not os.path.exists(results_dir):
            os.makedirs(results_dir)
            
        data = body.model_dump()
        artist_input = data.get("artistName") or "Unknown_Artist"
        
        parsed = parse_artist_name(artist_input)
        artist_name = parsed["safe_filename"]
        
        artist_name = re.sub(r'[<>:"/\\|?*]', '', artist_name).replace(" ", "_")
        if not artist_name: artist_name = "Unknown_Artist"
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"analysis_{artist_name}_{timestamp}.json"
        
        file_path = os.path.join(results_dir, filename)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            
        txt_filename = f"manuscript_{artist_name}_{timestamp}.txt"
        txt_path = os.path.join(results_dir, txt_filename)
        
        try:
            techniques_list = data.get("techniques", [])
            techniques_text = "\n".join([f"{i+1}. {t.get('name')} ({t.get('prominence')}%): {t.get('description')}" for i, t in enumerate(techniques_list[:10])])
            
            vocal_range = data.get("vocalRange", {})
            
            report = f"""
VOCALPRINT AI - ARCHIVAL MANUSCRIPT
====================================
Subject: {data.get('artistName', 'N/A')}
Classification: {vocal_range.get('classification', 'N/A')}
Ambitus: {vocal_range.get('low', 'N/A')} - {vocal_range.get('high', 'N/A')}
Tempo (data.get('tempo')): {data.get('tempo', 'N/A')} BPM
Tonality (data.get('key')): {data.get('key', 'N/A')}

EXPERT VERDICT & COMPARISON:
---------------------------
{data.get('expertVerdict', 'N/A')}

TIMBRAL PROFILE:
----------------
{data.get('timbre', {}).get('description', 'N/A')}

PRIMARY VOCAL CHARACTERISTICS (TOP 10):
---------------------------------------
{techniques_text if techniques_text else 'N/A'}

---
Generated by VocalPrint AI // {datetime.now().year}
"""
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(report.strip())
        except Exception as txt_err:
            print(f"Error saving TXT manuscript: {txt_err}")

        counter_values = {"request_count": User.request_count + 1}
        if body.isDeepResearchEnabled:
            counter_values["deep_research_count"] = User.deep_research_count + 1
        if body.isSpectralEnabled:
            counter_values["spectral_count"] = User.spectral_count + 1
        await db.execute(
            update(User).where(User.id == current_user.id).values(**counter_values)
        )
        await db.commit()

        return {"status": "success", "filename": filename, "path": file_path}
    except Exception as e:
        await db.rollback()
        log_server_error("analysis.save_result", e)
        raise HTTPException(status_code=500, detail="Internal error")