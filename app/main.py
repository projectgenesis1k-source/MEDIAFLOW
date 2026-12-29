
import re
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

app = FastAPI(title="MEDIAFLOW")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class LinkRequest(BaseModel):
    url: str

def validate_youtube_url(url):
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower().split(":")[0]

    if host not in {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "www.youtube-nocookie.com"
    }:
        return False

    if host == "youtu.be":
        return bool(parsed.path.strip("/"))

    if parsed.path == "/watch":
        return bool(parse_qs(parsed.query).get("v"))

    return bool(re.fullmatch(
        r"/(shorts|embed)/[A-Za-z0-9_-]+/?",
        parsed.path
    ))

@app.get("/")
def home():
    return FileResponse("index.html")

@app.get("/health")
def health():
    return {"status": "online", "app": "MEDIAFLOW"}

@app.post("/api/validate")
def validate_link(data: LinkRequest):
    if not validate_youtube_url(data.url):
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid YouTube URL."
        )

    return {
        "valid": True,
        "message": "YouTube link recognised.",
        "download_status": "Use an authorised download source."
    }
