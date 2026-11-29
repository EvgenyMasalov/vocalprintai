import os
import json
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update
from sqlalchemy.future import select
from pydantic import BaseModel

from database import get_db
from models import User
from schemas import UserResponse
from dependencies import get_current_admin_user
from error_utils import log_server_error

ALLOWED_RAG_EXTENSIONS = {'.pdf', '.txt', '.csv', '.xls', '.xlsx', '.doc', '.docx', '.rtf', '.md'}
MAX_RAG_FILE_SIZE = 100 * 1024 * 1024  # 100MB


def _drive_time_to_epoch(value) -> float:
    """Normalize Google Drive ISO timestamps to epoch seconds."""
    if not value:
        return 0.0
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0

router = APIRouter(tags=["Admin"])

@router.get("/admin/clients", response_model=list[UserResponse])
async def get_clients(db: AsyncSession = Depends(get_db), current_admin: User = Depends(get_current_admin_user)):
    result = await db.execute(select(User).order_by(User.created_at.desc()))
    return result.scalars().all()

@router.get("/admin/stats", response_model=list[UserResponse])
async def get_user_stats(db: AsyncSession = Depends(get_db), current_admin: User = Depends(get_current_admin_user)):
    result = await db.execute(select(User).order_by(User.created_at.desc()))
    return result.scalars().all()

class ReplenishRequest(BaseModel):
    username: str
    amount: int

@router.post("/user/replenish")
async def replenish_balance(req: ReplenishRequest, db: AsyncSession = Depends(get_db), current_admin: User = Depends(get_current_admin_user)):
    result = await db.execute(select(User).filter(User.username == req.username))
    user = result.scalars().first()
    if user:
        await db.execute(
            update(User)
            .where(User.id == user.id)
            .values(
                balance=User.balance + req.amount,
                replenishment_total=User.replenishment_total + req.amount,
            )
        )
        await db.commit()
        await db.refresh(user)
        return {"status": "success", "new_balance": user.balance}
    raise HTTPException(status_code=404, detail="User not found")

@router.get("/admin/generations")
async def get_last_generations(current_admin: User = Depends(get_current_admin_user)):
    results_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'results')
    if not os.path.exists(results_dir):
        return []
    
    files = sorted(
        [f for f in os.listdir(results_dir) if f.endswith('.json')],
        key=lambda x: os.path.getmtime(os.path.join(results_dir, x)),
        reverse=True
    )[:5]
    
    generations = []
    for f in files:
        try:
            with open(os.path.join(results_dir, f), 'r', encoding='utf-8') as file:
                data = json.load(file)
                generations.append({
                    "filename": f,
                    "artist": data.get("artistName"),
                    "timestamp": os.path.getmtime(os.path.join(results_dir, f)),
                })
        except:
            continue
    return generations

@router.delete("/admin/users/delete-zero-balance")
async def delete_zero_balance_users(
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    try:
        print(f"DEBUG: delete_zero_balance_users called")
        stmt = select(User).filter(User.balance == 0, User.is_admin == False)
        result = await db.execute(stmt)
        users_to_delete = result.scalars().all()
        
        print(f"DEBUG: Found {len(users_to_delete)} users to delete")
        deleted_count = 0
        for user in users_to_delete:
            print(f"DEBUG: Deleting user ID {user.id}")
            await db.delete(user)
            deleted_count += 1
            
        if deleted_count > 0:
            await db.commit()
            print(f"DEBUG: Successfully committed deletion of {deleted_count} users")
        else:
            print("DEBUG: No users to delete, skipping commit")
            
        return {"status": "success", "deleted_count": deleted_count}
    except Exception as e:
        log_server_error("admin.delete_zero_balance", e)
        await db.rollback()
        raise HTTPException(status_code=500, detail="Internal error")

@router.delete("/admin/users/{user_id}")
async def delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    if user_id == current_admin.id:
        raise HTTPException(status_code=403, detail="Cannot delete yourself")
    try:
        print(f"DEBUG: delete_user called for ID: {user_id}")
        result = await db.execute(select(User).filter(User.id == user_id))
        user = result.scalars().first()
        
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
            
        if user.is_admin:
            raise HTTPException(status_code=403, detail="Cannot delete an admin user")
            
        await db.delete(user)
        await db.commit()
        return {"status": "success"}
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        await db.rollback()
        log_server_error("admin.delete_user", e)
        raise HTTPException(status_code=500, detail="Internal error")

@router.get("/admin/gdrive/status")
async def get_gdrive_status(current_admin: User = Depends(get_current_admin_user)):
    try:
        from google_drive import is_authenticated, RAG_FOLDER_NAME
        authenticated = is_authenticated()
        return {"authenticated": authenticated, "folder": RAG_FOLDER_NAME}
    except Exception as e:
        log_server_error("admin.gdrive_status", e)
        return {"authenticated": False}

@router.get("/admin/rag/files")
async def get_rag_files(current_admin: User = Depends(get_current_admin_user)):
    try:
        gdrive_files = []
        try:
            import asyncio
            from google_drive import list_files as gdrive_list
            loop = asyncio.get_event_loop()
            drive_items = await loop.run_in_executor(None, gdrive_list)
            for item in drive_items:
                gdrive_files.append({
                    "filename": item["name"],
                    "size": int(item.get("size", 0)),
                    "last_modified": _drive_time_to_epoch(item.get("modifiedTime", "")),
                    "source": "gdrive"
                })
        except Exception as e:
            print(f"[GDrive] list_files error: {e}")

        knowledge_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'knowledge')
        local_files = []
        if os.path.exists(knowledge_dir):
            for f in os.listdir(knowledge_dir):
                file_path = os.path.join(knowledge_dir, f)
                if os.path.isfile(file_path) and os.path.getsize(file_path) > 0:
                    if not any(g["filename"] == f for g in gdrive_files):
                        stats = os.stat(file_path)
                        local_files.append({
                            "filename": f,
                            "size": stats.st_size,
                            "last_modified": stats.st_mtime,
                            "source": "local"
                        })

        return gdrive_files + local_files
    except Exception as e:
        log_server_error("admin.rag_files", e)
        raise HTTPException(status_code=500, detail="Internal error")

@router.post("/admin/rag/upload")
async def upload_rag_file(file: UploadFile = File(...), current_admin: User = Depends(get_current_admin_user)):
    try:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ALLOWED_RAG_EXTENSIONS:
            allowed_str = ", ".join(ALLOWED_RAG_EXTENSIONS)
            raise HTTPException(status_code=400, detail=f"Unsupported file type. Allowed: {allowed_str}")

        file.file.seek(0, os.SEEK_END)
        size = file.file.tell()
        file.file.seek(0)

        if size > MAX_RAG_FILE_SIZE:
            raise HTTPException(status_code=400, detail="File too large. Max 100MB.")
        if size == 0:
            raise HTTPException(status_code=400, detail="File is empty.")

        content = await file.read()
        safe_name = os.path.basename(file.filename) or "upload"

        try:
            import asyncio
            from google_drive import upload_file as gdrive_upload
            loop = asyncio.get_event_loop()
            mimetype = file.content_type or "application/octet-stream"
            file_id = await loop.run_in_executor(
                None, lambda: gdrive_upload(safe_name, content, mimetype)
            )
            print(f"[GDrive] Uploaded '{safe_name}' -> file_id={file_id}")
        except Exception as gdrive_err:
            log_server_error("admin.rag_upload.gdrive", gdrive_err)
            raise HTTPException(status_code=502, detail="Knowledge source unavailable")

        knowledge_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'knowledge')
        if not os.path.exists(knowledge_dir):
            os.makedirs(knowledge_dir)

        file_path = os.path.join(knowledge_dir, safe_name)
        with open(file_path, "wb") as f:
            f.write(b"")

        return {"status": "success", "filename": safe_name, "size": size, "file_id": file_id}
    except HTTPException as e:
        raise e
    except Exception as e:
        log_server_error("admin.rag_upload", e)
        raise HTTPException(status_code=500, detail="Internal error")
