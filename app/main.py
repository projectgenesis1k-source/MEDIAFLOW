
import os
import uuid
import subprocess
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

app = FastAPI(
    title="MEDIAFLOW",
    description="Convert your authorized media files."
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DOWNLOAD_DIR = Path("downloads")
DOWNLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_INPUTS = {
    ".mp4", ".mkv", ".mov", ".webm",
    ".mp3", ".wav", ".m4a", ".aac", ".flac"
}

ALLOWED_OUTPUTS = {"mp3", "mp4", "mkv", "wav"}

@app.get("/")
def home():
    return {
        "app": "MEDIAFLOW",
        "status": "online",
        "message": "Your media. Your format."
    }

@app.get("/health")
def health():
    return {"status": "healthy"}

@app.post("/convert")
async def convert_media(
    file: UploadFile = File(...),
    output_format: str = Form(...)
):
    extension = Path(file.filename or "").suffix.lower()

    if extension not in ALLOWED_INPUTS:
        raise HTTPException(400, "Unsupported input file.")

    output_format = output_format.lower().strip()

    if output_format not in ALLOWED_OUTPUTS:
        raise HTTPException(400, "Unsupported output format.")

    if not file.filename:
        raise HTTPException(400, "Please select a file.")

    job_id = uuid.uuid4().hex
    input_path = DOWNLOAD_DIR / f"{job_id}{extension}"
    output_path = DOWNLOAD_DIR / f"{job_id}.{output_format}"

    try:
        size = 0

        with input_path.open("wb") as destination:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break

                size += len(chunk)

                if size > 500 * 1024 * 1024:
                    raise HTTPException(413, "File exceeds 500 MB.")

                destination.write(chunk)

        command = [
            "ffmpeg",
            "-y",
            "-i", str(input_path),
        ]

        if output_format == "mp3":
            command += ["-vn", "-codec:a", "libmp3lame", "-b:a", "192k"]
        elif output_format == "wav":
            command += ["-vn", "-codec:a", "pcm_s16le"]
        elif output_format == "mp4":
            command += ["-codec:v", "libx264", "-codec:a", "aac"]
        elif output_format == "mkv":
            command += ["-codec", "copy"]

        command.append(str(output_path))

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=600
        )

        if result.returncode != 0 or not output_path.exists():
            raise HTTPException(400, "Conversion failed. Check the input file.")

        return FileResponse(
            path=str(output_path),
            filename=f"MEDIAFLOW_{job_id}.{output_format}"
        )

    except HTTPException:
        raise
    except subprocess.TimeoutExpired:
        raise HTTPException(408, "Conversion timed out.")
    except Exception:
        raise HTTPException(500, "Something went wrong.")
    finally:
        if input_path.exists():
            input_path.unlink()

