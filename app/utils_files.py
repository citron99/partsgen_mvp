import base64
from pathlib import Path

def file_to_base64(path: str) -> str:
    p = Path(path)
    data = p.read_bytes()
    return base64.b64encode(data).decode("utf-8")

def guess_mime(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext in [".jpg", ".jpeg"]:
        return "image/jpeg"
    if ext in [".png"]:
        return "image/png"
    if ext in [".pdf"]:
        return "application/pdf"
    return "application/octet-stream"