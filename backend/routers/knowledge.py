import os
import uuid
import re
from fastapi import APIRouter, Depends, HTTPException

from models import User
from schemas import TempKnowledge
from dependencies import get_current_user
from file_parsers import PARSERS, parse_text
from error_utils import log_server_error

ALLOWED_RAG_EXTENSIONS = {'.pdf', '.txt', '.csv', '.xls', '.xlsx', '.doc', '.docx', '.rtf', '.md'}

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])

@router.get("/list")
async def list_knowledge_files():
    try:
        knowledge_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'knowledge')
        if not os.path.exists(knowledge_dir):
            return {"files": []}
        
        files = [f for f in os.listdir(knowledge_dir) 
                 if os.path.isfile(os.path.join(knowledge_dir, f)) 
                 and any(f.lower().endswith(ext) for ext in ALLOWED_RAG_EXTENSIONS)]
        return {"files": files}
    except Exception as e:
        log_server_error("knowledge.list", e)
        raise HTTPException(status_code=500, detail="Internal error")

@router.get("/read/{filename}")
async def read_knowledge_file(filename: str):
    try:
        safe_filename = os.path.basename(filename)
        knowledge_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'knowledge')
        content_path = os.path.join(knowledge_dir, safe_filename)
        
        if not os.path.exists(content_path):
            raise HTTPException(status_code=404, detail="File not found")
            
        ext = os.path.splitext(safe_filename)[1].lower()
        
        is_stub = os.path.getsize(content_path) == 0
        
        content = b""
        if is_stub:
            try:
                from google_drive import download_file as gdrive_download
                content = gdrive_download(safe_filename)
                if content is None:
                    raise HTTPException(status_code=502, detail="Knowledge source unavailable")
            except HTTPException:
                raise
            except Exception as e:
                log_server_error("knowledge.read.drive", e)
                raise HTTPException(status_code=502, detail="Knowledge source unavailable")
        else:
            with open(content_path, "rb") as f:
                content = f.read()

        parser = PARSERS.get(ext, parse_text)
        text_content = parser(content)
            
        return {"filename": safe_filename, "content": text_content}
    except HTTPException:
        raise
    except Exception as e:
        log_server_error("knowledge.read", e)
        raise HTTPException(status_code=500, detail="Internal error")

@router.post("/temp")
async def create_temp_knowledge(data: TempKnowledge, current_user: User = Depends(get_current_user)):
    try:
        knowledge_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'knowledge')
        if not os.path.exists(knowledge_dir):
            os.makedirs(knowledge_dir)
            
        safe_username = re.sub(r'[^a-zA-Z0-9]', '_', current_user.username)
        filename = f"temp_user_{safe_username}_{uuid.uuid4().hex[:8]}.md"
        file_path = os.path.join(knowledge_dir, filename)
        
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(data.content)
            
        return {"status": "success", "filename": filename}
    except Exception as e:
        log_server_error("knowledge.create_temp", e)
        raise HTTPException(status_code=500, detail="Internal error")

@router.delete("/temp/{filename}")
async def delete_temp_knowledge(filename: str, current_user: User = Depends(get_current_user)):
    try:
        safe_filename = os.path.basename(filename)
        
        if not safe_filename.startswith("temp_user_"):
            raise HTTPException(status_code=403, detail="Cannot delete core knowledge files")
            
        safe_username = re.sub(r'[^a-zA-Z0-9]', '_', current_user.username)
        if f"_user_{safe_username}_" not in safe_filename and not current_user.is_admin:
             raise HTTPException(status_code=403, detail="Access denied: You don't own this file")

        knowledge_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'knowledge')
        content_path = os.path.join(knowledge_dir, safe_filename)
        
        if os.path.exists(content_path):
            os.remove(content_path)
            return {"status": "success"}
        else:
            return {"status": "ignored", "detail": "File not found"}
    except Exception as e:
        if isinstance(e, HTTPException): raise e
        log_server_error("knowledge.delete_temp", e)
        raise HTTPException(status_code=500, detail="Internal error")
