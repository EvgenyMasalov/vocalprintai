import asyncio
import os
import librosa
import numpy as np
from fastapi import BackgroundTasks
from utils import estimate_key

def process_audio(file_path: str):
    """Core Spectral Analysis Pipeline using Librosa"""
    y, sr = librosa.load(file_path, sr=22050)
    
    # 1. Spectral Analysis Pipeline
    mfccs = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
    mfcc_mean = np.mean(mfccs, axis=1).tolist()
    
    centroid = librosa.feature.spectral_centroid(y=y, sr=sr)
    centroid_mean = float(np.mean(centroid))
    
    # Use yin instead of pyin for speed
    f0 = librosa.yin(y, fmin=librosa.note_to_hz('C2'), fmax=librosa.note_to_hz('C7'), sr=sr)
    f0_clean = f0[~np.isnan(f0)]
    f0_stability = float(np.std(f0_clean)) if len(f0_clean) > 0 else 0.0
    
    zcr = librosa.feature.zero_crossing_rate(y)
    zcr_mean = float(np.mean(zcr))
    
    rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr)
    rolloff_mean = float(np.mean(rolloff))
    
    contrast = librosa.feature.spectral_contrast(y=y, sr=sr)
    contrast_mean = np.mean(contrast, axis=1).tolist()

    # 2. Beat & Tempo Analysis
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    tempo_val = float(tempo[0]) if hasattr(tempo, "__len__") else float(tempo)

    # 3. Key Detection (New)
    detected_key = estimate_key(y, sr)

    return {
        "mfcc": mfcc_mean,
        "f0_stability": f0_stability,
        "spectral_centroid": centroid_mean,
        "zero_crossing_rate": zcr_mean,
        "spectral_rolloff": rolloff_mean,
        "spectral_contrast": contrast_mean,
        "tempo": tempo_val,
        "key": detected_key,
        "duration": float(librosa.get_duration(y=y, sr=sr))
    }

async def run_analysis_pipeline(
    wav_path: str,
    artist: str,
    track_title: str,
    is_collaboration: bool,
    feat_info: dict,
    background_tasks: BackgroundTasks,
    temp_files: list = None,
    force_feat: bool = False
):
    """Unified pipeline for vocal separation and spectral analysis."""
    from vocal_separator import get_vocal_separator
    from gender_classifier import VocalGenderClassifier

    vocal_path = None
    female_vocal_path = None
    vocal_separation_used = False
    analyzed_vocal = "mixed"
    gender_stats = None
    analysis_path = wav_path
    separation_skipped = False
    separation_warning = None

    if is_collaboration:
        separator = get_vocal_separator()
        cpu_only = separator.device != "cuda"

        if cpu_only and not force_feat:
            separation_skipped = True
            separation_warning = (
                "CPU-only: автоматическое разделение вокала отключено. "
                "Включите чекбокс feat, чтобы принудительно запустить Demucs "
                "(на CPU это может занять несколько минут)."
            )
            print("[Main] CPU-only: automatic Demucs separation skipped (use feat checkbox to force it)")
        else:
            if cpu_only:
                separation_warning = (
                    "Разделение вокала на CPU запущено принудительно — "
                    "это может занять несколько минут."
                )
                print("[Main] WARNING: forced Demucs separation on CPU may take minutes")
            print(f"[Main] Starting vocal separation pipeline for: {artist} - {track_title}")
            try:
                loop = asyncio.get_event_loop()
                vocal_path = await loop.run_in_executor(None, separator.separate_vocals, wav_path)

                if vocal_path:
                    print(f"[Main] Vocal stem extracted: {vocal_path}")
                    vocal_separation_used = True

                    classifier = VocalGenderClassifier()
                    gender_stats = await loop.run_in_executor(None, classifier.get_gender_stats, vocal_path)
                    female_vocal_path = await loop.run_in_executor(None, classifier.extract_female_vocal, vocal_path)

                    if female_vocal_path:
                        analysis_path = female_vocal_path
                        analyzed_vocal = "female"
                    else:
                        analysis_path = vocal_path
                        analyzed_vocal = "vocal_stem"
                else:
                    print(f"[Main] Vocal separation failed, analyzing full mix")
            except Exception as sep_error:
                print(f"[Main] Vocal separation error: {sep_error}, falling back to full mix")

    # Core Analysis
    loop = asyncio.get_event_loop()
    metrics = await loop.run_in_executor(None, process_audio, analysis_path)

    # 4. AI Enrichment (Polza AI)
    ai_verified = False
    try:
        from services.metadata_ai_service import get_track_metadata
        ai_data = await get_track_metadata(artist, track_title)
        if ai_data.get("bpm"):
            metrics["tempo"] = ai_data["bpm"]
            ai_verified = True
        if ai_data.get("key"):
            metrics["key"] = ai_data["key"]
            ai_verified = True
    except Exception as e:
        print(f"[Main] AI metadata enrichment skipped: {e}")
    
    metrics["ai_verified_metadata"] = ai_verified

    # Cleanup
    all_temp = (temp_files or []) + [vocal_path, female_vocal_path]
    def cleanup_files(*paths):
        for path in paths:
            if path and os.path.exists(path):
                try:
                    os.remove(path)
                except Exception as e:
                    print(f"Error cleaning up {path}: {e}")
    
    background_tasks.add_task(cleanup_files, *all_temp)

    return {
        "status": "success",
        "artist": artist,
        "track": track_title,
        "metrics": metrics,
        "collaboration": {
            "is_collaboration": is_collaboration,
            "vocal_separation_used": vocal_separation_used,
            "separation_skipped": separation_skipped,
            "separation_warning": separation_warning,
            "analyzed_vocal": analyzed_vocal,
            "primary_artist": feat_info.get("primary_artist"),
            "featured_artists": feat_info.get("featured_artists", []),
            "clean_title": feat_info.get("clean_title", track_title),
            "trigger": feat_info.get("trigger"),
            "gender_stats": gender_stats
        }
    }