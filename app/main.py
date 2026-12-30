
import re
import json
from urllib.parse import urlparse, parse_qs
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from pathlib import Path
import subprocess
import tempfile
import uuid
from pathlib import Path
import subprocess
import tempfile
import uuid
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
        "youtu.be"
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
        "message": "YouTube link recognised."
    }

@app.post("/api/preview")
def preview_link(data: LinkRequest):
    if not validate_youtube_url(data.url):
        raise HTTPException(
            status_code=400,
            detail="Please enter a valid YouTube URL."
        )

    endpoint = (
        "https://www.youtube.com/oembed?format=json&url="
        + data.url
    )

    try:
        request = Request(
            endpoint,
            headers={"User-Agent": "MEDIAFLOW/1.0"}
        )

        with urlopen(request, timeout=15) as response:
            video = json.loads(response.read().decode("utf-8"))

        return {
            "title": video.get("title"),
            "channel": video.get("author_name"),
            "thumbnail": video.get("thumbnail_url")
        }

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Unable to retrieve video information."
        )

@app.post("/api/convert")
async def convert_media(
    file: UploadFile = File(...),
    format: str = Form(...)
):
    if format not in {"mp3", "mp4", "mkv"}:
        raise HTTPException(
            status_code=400,
            detail="Unsupported output format."
        )

    allowed_types = {
        "audio/mpeg",
        "audio/mp3",
        "audio/wav",
        "audio/x-wav",
        "audio/mp4",
        "video/mp4",
        "video/webm",
        "video/x-matroska",
        "application/octet-stream"
    }

    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Unsupported media file type."
        )

    work_dir = Path(tempfile.mkdtemp(prefix="mediaflow_"))
    input_path = work_dir / "input_media"
    output_path = work_dir / f"mediaflow_output.{format}"

    try:
        with input_path.open("wb") as buffer:
            while chunk := await file.read(1024 * 1024):
                buffer.write(chunk)

        command = [
            "ffmpeg",
            "-y",
            "-i", str(input_path),
        ]

        if format == "mp3":
            command += ["-vn", "-codec:a", "libmp3lame", "-q:a", "2"]

        elif format == "mp4":
            command += [
                "-c:v", "libx264",
                "-c:a", "aac",
                "-movflags", "+faststart"
            ]

        elif format == "mkv":
            command += ["-c", "copy"]

        command.append(str(output_path))

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=300
        )

        if result.returncode != 0 or not output_path.exists():
            raise HTTPException(
                status_code=400,
                detail="Conversion failed. Please check your media file."
            )

        return FileResponse(
            path=str(output_path),
            filename=f"MEDIAFLOW.{format}"
        )

    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=408,
            detail="Conversion took too long."
        )

    finally:
        await file.close()
