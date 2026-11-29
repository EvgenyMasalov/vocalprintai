import os
import uuid
import shutil
from pathlib import Path
from typing import List
from fastapi import FastAPI, UploadFile, File, BackgroundTasks, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel
from dotenv import load_dotenv
from jose import JWTError, jwt
import os
import uuid
import shutil
from typing import List

# Единый источник JWT-секрета — backend/.env основного сервиса.
# Локальный .env подгружается вторым (GEMINI_API_KEY, прокси) и не переопределяет SECRET_KEY.
MAIN_BACKEND_ENV = Path(__file__).resolve().parents[2] / "backend" / ".env"
load_dotenv(dotenv_path=MAIN_BACKEND_ENV)
load_dotenv()

SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY or len(SECRET_KEY) < 32:
    raise RuntimeError("SECRET_KEY must be set to >=32 chars")
ALGORITHM = "HS256"

# Import our services
from gemini_service import run_deep_research
from pdf_service import generate_pdf

app = FastAPI(title="Deep Research Gemini API")

# OAuth2 scheme
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/token", auto_error=False)

async def get_current_user(token: str = Depends(oauth2_scheme)):
    if not token:
        # For MVP, if token is missing but it's local dev, maybe allow? 
        # No, let's be strict.
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

# Enable CORS for the local static UI on :5050 only
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CORS_ORIGINS", "http://127.0.0.1:5050,http://localhost:5050"
    ).split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {'.pdf', '.txt', '.docx', '.doc', '.md'}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB

# In-memory storage for tasks
tasks = {}

class ResearchRequest(BaseModel):
    prompt: str
    file_ids: List[str]

@app.get("/")
async def root():
    return {"message": "Deep Research Gemini API is running", "docs": "/docs"}

@app.post("/api/upload")
async def upload_files(files: List[UploadFile] = File(...), user: dict = Depends(get_current_user)):
    import asyncio
    loop = asyncio.get_event_loop()
    
    if len(files) > 10:
        raise HTTPException(status_code=400, detail="Maximum 10 files allowed")
    
    file_ids = []
    for file in files:
        # Validate extension
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")
            
        file_id = str(uuid.uuid4())
        file_path = os.path.join(UPLOAD_DIR, f"{file_id}_{file.filename}")
        
        # Save and check size
        # Check size beforehand if possible, else check after
        if getattr(file, "size", 0) > MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail="File too large")
            
        with open(file_path, "wb") as buffer:
            await loop.run_in_executor(None, shutil.copyfileobj, file.file, buffer)
            
        if os.path.getsize(file_path) > MAX_FILE_SIZE:
            os.remove(file_path)
            raise HTTPException(status_code=400, detail="File too large")
                
        file_ids.append({"id": file_id, "name": file.filename})
    
    return {"file_ids": file_ids}

@app.post("/api/research/start")
async def start_research(request: ResearchRequest, background_tasks: BackgroundTasks, user: dict = Depends(get_current_user)):
    task_id = str(uuid.uuid4())
    user_id = user.get("sub")
    
    tasks[task_id] = {
        "progress": 0,
        "status_text": "INITIATING...",
        "is_complete": False,
        "report_markdown": None,
        "pdf_path": None,
        "user_id": user_id  # Associate task with user
    }
    
    # Get paths of uploaded files by IDs
    file_paths = []
    # In this MVP, we assume file IDs are unique parts of filenames in UPLOAD_DIR
    for f_id in request.file_ids:
        for filename in os.listdir(UPLOAD_DIR):
            if filename.startswith(f_id):
                file_paths.append(os.path.join(UPLOAD_DIR, filename))
    
    background_tasks.add_task(run_deep_research, task_id, request.prompt, file_paths, tasks)
    
    return {"task_id": task_id}

@app.get("/api/research/status/{task_id}")
async def get_status(task_id: str, user: dict = Depends(get_current_user)):
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    # Check ownership
    if tasks[task_id].get("user_id") != user.get("sub"):
        raise HTTPException(status_code=403, detail="Access denied")
        
    return tasks[task_id]

@app.get("/api/download/{task_id}")
async def download_report(task_id: str, user: dict = Depends(get_current_user)):
    if task_id not in tasks:
         raise HTTPException(status_code=404, detail="Task not found")
         
    # Check ownership
    if tasks[task_id].get("user_id") != user.get("sub"):
        raise HTTPException(status_code=403, detail="Access denied")
        
    if not tasks[task_id]["is_complete"]:
        raise HTTPException(status_code=400, detail="Report not ready")
    
    if not tasks[task_id].get("pdf_path"):
        # Generate PDF on the fly
        pdf_path = generate_pdf(task_id, tasks[task_id]["report_markdown"])
        tasks[task_id]["pdf_path"] = pdf_path
        
    return FileResponse(tasks[task_id]["pdf_path"], filename=f"research_report_{task_id}.pdf")
