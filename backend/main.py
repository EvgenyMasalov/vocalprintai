from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, status, BackgroundTasks, Request, Form
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
import librosa
import numpy as np
import os
import shutil
import tempfile
import uuid
import requests
import io
import PyPDF2
import docx
import pandas as pd
from datetime import timedelta
import logging

try:
    from music_parser import MusicMetadataParser
    MUSIC_PARSER_AVAILABLE = True
except Exception as e:
    MUSIC_PARSER_AVAILABLE = False
    print(f"[Warning] MusicMetadataParser initialization failed: {e}")

from database import engine, Base, get_db
from models import User
from schemas import UserCreate, UserResponse, Token, TempKnowledge
from auth_utils import verify_password, get_password_hash, create_access_token, ACCESS_TOKEN_EXPIRE_MINUTES, SECRET_KEY, ALGORITHM
from jose import JWTError, jwt
from dependencies import get_current_user, get_current_admin_user

ADMIN_SECRET = os.getenv("ADMIN_SECRET", "vocalprint_admin_dev_secret")

ALLOWED_RAG_EXTENSIONS = {'.pdf', '.txt', '.csv', '.xls', '.xlsx', '.doc', '.docx', '.rtf', '.md'}
MAX_RAG_FILE_SIZE = 100 * 1024 * 1024  # 100MB

app = FastAPI()

# Explicit frontend origins only; no wildcard with credentials.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

@app.get("/")
async def root():
    return {"message": "VocalPrint AI API is running"}

@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    import asyncio, numpy as np
    def _warm_up():
        # 1. Прогрев librosa
        y = np.zeros(22050, dtype=np.float32)
        librosa.feature.mfcc(y=y, sr=22050, n_mfcc=13)
        librosa.feature.spectral_centroid(y=y, sr=22050)
        librosa.yin(y, fmin=librosa.note_to_hz('C2'), fmax=librosa.note_to_hz('C7'))
        print("[startup] librosa прогрет и готов к работе.", flush=True)
        
        # 2. Прогрев модели Demucs (vocal separator)
        try:
            from vocal_separator import get_vocal_separator
            separator = get_vocal_separator()
            separator._ensure_model_loaded()
            print("[startup] Модель Demucs загружена и готова к работе.", flush=True)
        except Exception as e:
            print(f"[startup] Ошибка при предзагрузке Demucs: {e}", flush=True)

    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _warm_up)

# Auth endpoints moved to routers/auth.py
from routers.auth import router as auth_router
app.include_router(auth_router)

from routers.knowledge import router as knowledge_router
app.include_router(knowledge_router)

from routers.analysis import router as analysis_router
app.include_router(analysis_router)

from routers.admin import router as admin_router
app.include_router(admin_router)

from routers.llm import router as llm_router
app.include_router(llm_router)

if __name__ == "__main__":
    import uvicorn

    # The old 8800 fell inside a Windows/Hyper-V excluded port range, so the
    # port is configurable. 8100 avoids those ranges and the local
    # translateprint-ai project, which serves on 8080.
    port = int(os.getenv("BACKEND_PORT", "8100"))
    uvicorn.run(app, host="0.0.0.0", port=port)
