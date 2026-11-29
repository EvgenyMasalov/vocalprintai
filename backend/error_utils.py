import uuid


def log_server_error(scope: str, exc: Exception) -> str:
    """Log an exception with a request id, keeping the message ASCII-safe on cp1251 consoles."""
    request_id = uuid.uuid4().hex[:12]
    detail = str(exc).encode("ascii", "backslashreplace").decode("ascii")
    print(
        f"[ERROR][{request_id}] {scope}: {type(exc).__name__}: {detail}",
        flush=True,
    )
    return request_id
