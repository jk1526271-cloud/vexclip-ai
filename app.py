import os, re, uuid, shutil, subprocess
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).parent
WORK = ROOT / "work"
WORK.mkdir(exist_ok=True)
app = FastAPI(title="VEXCLIP AI")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or "Processing failed")[-1800:])
    return p.stdout

def valid_video_url(url):
    try:
        p = urlparse(url)
        return p.scheme in ("http", "https") and p.netloc.lower() in {
            "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be",
            "youtube-nocookie.com", "www.youtube-nocookie.com"
        }
    except Exception:
        return False

def duration_seconds(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
    return float(out.strip())

def transcript_segments(video):
    # Optional transcription. If Whisper is unavailable, use evenly spaced segments.
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel(os.getenv("WHISPER_MODEL", "tiny"), device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(video), vad_filter=True)
        result = []
        for s in segments:
            txt = (s.text or "").strip()
            if txt:
                result.append((float(s.start), float(s.end), txt))
        return result
    except Exception:
        return []

def make_ranges(video, clip_len, count):
    total = duration_seconds(video)
    if total < 8:
        raise ValueError("Video bahut chhota hai. Kam se kam 8 seconds ka video dein.")
    clip_len = max(15, min(int(clip_len), 90))
    count = max(1, min(int(count), 15))
    transcript = transcript_segments(video)
    ranges = []
    if transcript:
        # Score transcript windows using speech density and hook-like words.
        hooks = ["लेकिन", "क्यों", "कैसे", "सच", "गलती", "रहस्य", "शॉकिंग", "मगर",
                 "लेकिन", "important", "secret", "why", "how", "truth", "mistake",
                 "surprising", "never", "सबसे", "पहली", "आखिर"]
        candidates = []
        step = max(5, clip_len // 3)
        for start in range(0, max(1, int(total - min(clip_len, total)) + 1), step):
            end = min(total, start + clip_len)
            words = " ".join(t for a,b,t in transcript if b > start and a < end)
            if not words.strip():
                continue
            score = len(words.split()) + sum(words.lower().count(w.lower()) * 12 for w in hooks)
            candidates.append((score, start, end))
        candidates.sort(reverse=True)
        for score, start, end in candidates:
            if all(abs(start - old[0]) > clip_len * 0.65 for old in ranges):
                ranges.append((start, end))
            if len(ranges) >= count:
                break
    if not ranges:
        # Fallback: spaced highlights; these are candidate segments, not guaranteed viral moments.
        n = min(count, max(1, int(total // max(clip_len, 15))))
        if n == 1:
            starts = [max(0, (total - clip_len) / 2)]
        else:
            latest = max(0, total - clip_len)
            starts = [latest * i / (n - 1) for i in range(n)]
        ranges = [(s, min(total, s + clip_len)) for s in starts]
    return sorted(ranges), bool(transcript)

def export_clip(src, start, end, dest):
    # Center crop to vertical 9:16; pad if source is unusually narrow.
    vf = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"
    run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-i", str(src), "-t", f"{end-start:.2f}",
         "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dest)])

@app.get("/", response_class=HTMLResponse)
def home():
    return (ROOT / "static" / "index.html").read_text(encoding="utf-8")

@app.post("/api/process")
async def process(url: str = Form(""), file: UploadFile | None = File(None),
                  clip_length: int = Form(45), clip_count: int = Form(5)):
    job = uuid.uuid4().hex[:10]
    folder = WORK / job
    folder.mkdir(parents=True)
    try:
        if file and file.filename:
            suffix = Path(file.filename).suffix.lower()
            if suffix not in {".mp4", ".mov", ".mkv", ".webm", ".m4v"}:
                raise HTTPException(400, "MP4, MOV, MKV ya WEBM video upload karein.")
            source = folder / ("source" + suffix)
            with source.open("wb") as f:
                shutil.copyfileobj(file.file, f)
        elif url.strip():
            if not valid_video_url(url.strip()):
                raise HTTPException(400, "Valid YouTube URL paste karein.")
            # Download is intended only for videos the user owns or is authorized to use.
            source = folder / "source.mp4"
            try:
                run(["yt-dlp", "--no-playlist", "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
                     "--merge-output-format", "mp4", "-o", str(source), url.strip()])
            except Exception as e:
                raise HTTPException(400, "YouTube source fetch nahi ho paya. Video private/restricted ho sakta hai, ya platform access block kar raha ho. Apni authorized MP4 file upload karke try karein. Details: " + str(e))
            if not source.exists():
                found = list(folder.glob("source.*"))
                if not found:
                    raise HTTPException(400, "Video download nahi hua. Authorized video file upload karke try karein.")
                source = found[0]
        else:
            raise HTTPException(400, "YouTube link paste karein ya video file upload karein.")

        ranges, ai_used = make_ranges(source, clip_length, clip_count)
        outputs = []
        for i, (start, end) in enumerate(ranges, 1):
            name = f"clip_{i:02d}.mp4"
            export_clip(source, start, end, folder / name)
            outputs.append({"name": name, "url": f"/download/{job}/{name}",
                            "start": round(start, 1), "end": round(end, 1)})
        return {"job": job, "clips": outputs, "transcript_analysis": ai_used,
                "note": "Transcript-based candidate moments." if ai_used else
                "Transcript AI unavailable; clips are spaced sample segments. Install faster-whisper for transcript analysis."}
    except HTTPException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    except Exception as e:
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(500, str(e))

@app.get("/download/{job}/{filename}")
def download(job: str, filename: str):
    if not re.fullmatch(r"[a-f0-9]{10}", job) or not re.fullmatch(r"clip_[0-9]{2}\.mp4", filename):
        raise HTTPException(404, "Not found")
    path = WORK / job / filename
    if not path.exists():
        raise HTTPException(404, "Clip expire ho chuki hai ya nahi mili.")
    return FileResponse(path, media_type="video/mp4", filename=filename)

@app.get("/health")
def health():
    return {"status": "ok", "app": "VEXCLIP AI"}
