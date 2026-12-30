import re
import json
import shutil
import subprocess
import tempfile
import ipaddress
import socket

from pathlib import Path
from urllib.parse import urlparse, parse_qs
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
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
    media_url: str = Form(...),
    format: str = Form(...)
):
    import ipaddress
    import socket

    if format not in {"mp3", "mp4", "mkv"}:
        raise HTTPException(
            status_code=400,
            detail="Unsupported output format."
        )

    parsed = urlparse(media_url.strip())

    if parsed.scheme != "https" or not parsed.hostname:
        raise HTTPException(
            status_code=400,
            detail="Please provide a valid HTTPS media URL."
        )

    if parsed.username or parsed.password:
        raise HTTPException(
            status_code=400,
            detail="Authenticated URLs are not supported."
        )

    try:
        addresses = socket.getaddrinfo(
            parsed.hostname, 443, type=socket.SOCK_STREAM
        )

        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])
            if not ip.is_global:
                raise HTTPException(
                    status_code=400,
                    detail="This media URL is not allowed."
                )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Unable to verify media URL."
        )
        work_dir = None
        work_dir = Path(tempfile.mkdtemp(prefix="mediaflow_"))
    input_path = work_dir / "input_media"
    output_path = work_dir / f"MEDIAFLOW.{format}"

    completed = False

    try:
        request = Request(
            media_url,
            headers={"User-Agent": "MEDIAFLOW/1.0"}
        )

        with urlopen(request, timeout=30) as response:
            content_type = response.headers.get("Content-Type", "")
            if not (
                content_type.startswith("video/")
                or content_type.startswith("audio/")
                or content_type == "application/octet-stream"
            ):
                raise HTTPException(
                    status_code=400,
                    detail="The URL does not point to a supported media file."
                )

            total = 0
            with input_path.open("wb") as buffer:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > 500 * 1024 * 1024:
                        raise HTTPException(
                            status_code=413,
                            detail="Media file exceeds the 500 MB limit."
                        )
                    buffer.write(chunk)

        command = ["ffmpeg", "-y", "-i", str(input_path)]

        if format == "mp3":
            command += ["-vn", "-codec:a", "libmp3lame", "-q:a", "2"]
        elif format == "mp4":
            command += [
                "-c:v", "libx264",
                "-c:a", "aac",
                "-movflags", "+faststart"
            ]
        else:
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
                detail="Media conversion failed."
            )

        completed = True

        return FileResponse(
            path=str(output_path),
            filename=f"MEDIAFLOW.{format}",
            background=BackgroundTask(
                shutil.rmtree,
                work_dir,
                ignore_errors=True
            )
        )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Unable to process this media URL."
        )
        finally:
        if not completed and work_dir is not None:
            shutil.rmtree(work_dir, ignore_errors=True)
