"""Código31 personal singing-voice profiles.

These profiles use Seed-VC's reference-audio (zero-shot) conversion. They are not
fine-tuned models: a clean, dry recording is used as the target voice reference.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services import revoice

router = APIRouter()
HOME = Path.home() / ".ai-music-studio" / "codigo31"
PROFILES = HOME / "voice-profiles"
OUTPUTS = HOME / "converted-vocals"
_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()


class ImportProfile(BaseModel):
    path: str
    name: str = Field(min_length=1, max_length=60)


class ConvertRequest(BaseModel):
    vocal_path: str
    profile_id: str
    steps: int = Field(default=25, ge=8, le=50)


def _safe_id(value: str) -> bool:
    return bool(re.fullmatch(r"[a-f0-9]{12}", value))


def _profile_dir(profile_id: str) -> Path:
    if not _safe_id(profile_id):
        raise HTTPException(400, "Invalid voice profile ID.")
    path = (PROFILES / profile_id).resolve()
    if path.parent != PROFILES.resolve():
        raise HTTPException(400, "Invalid voice profile path.")
    return path


def _read_profile(profile_dir: Path) -> dict:
    meta = profile_dir / "profile.json"
    prompt = profile_dir / "prompt.wav"
    if not meta.is_file() or not prompt.is_file():
        raise HTTPException(404, "Voice profile not found or incomplete.")
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise HTTPException(500, "Could not read voice profile metadata.")
    return {**data, "id": profile_dir.name}


@router.get("/profiles")
async def list_profiles():
    PROFILES.mkdir(parents=True, exist_ok=True)
    items = []
    for folder in sorted(PROFILES.iterdir()):
        if folder.is_dir():
            try:
                items.append(_read_profile(folder))
            except HTTPException:
                continue
    return {"profiles": items, "folder": str(PROFILES),
            "mode": "reference-audio", "description": "Zero-shot singing voice conversion; no model training."}


@router.post("/profiles/import")
async def import_profile(req: ImportProfile):
    if not req.name.strip():
        raise HTTPException(400, "Voice profile name cannot be blank.")
    source = Path(req.path).expanduser()
    if not source.is_file():
        raise HTTPException(400, "Audio file not found.")
    if source.suffix.lower() not in {".wav", ".flac", ".aif", ".aiff"}:
        raise HTTPException(400, "Use a WAV, FLAC or AIFF vocal recording.")
    if source.stat().st_size > 150 * 1024 * 1024:
        raise HTTPException(400, "The reference recording is too large (maximum 150 MB).")
    try:
        audio, sr = sf.read(str(source), dtype="float32", always_2d=True)
    except Exception as exc:
        raise HTTPException(400, f"Could not read the audio file: {exc}")
    if sr < 16000 or sr > 96000 or len(audio) == 0:
        raise HTTPException(400, "Audio sample rate must be between 16 and 96 kHz.")
    seconds = len(audio) / sr
    if not 4.0 <= seconds <= 30.0:
        raise HTTPException(400, "Choose a clean vocal phrase between 4 and 30 seconds (ideally 8–15 seconds).")
    mono = audio.mean(axis=1)
    if not np.isfinite(mono).all() or float(np.max(np.abs(mono))) < 0.01:
        raise HTTPException(400, "The recording is silent or invalid.")
    # Keep the reference mono and safely below clipping; do not apply pitch correction or denoising.
    peak = float(np.max(np.abs(mono)))
    mono = mono * min(1.0, 0.89 / peak)
    profile_id = uuid.uuid4().hex[:12]
    folder = _profile_dir(profile_id)
    folder.mkdir(parents=True, exist_ok=False)
    sf.write(str(folder / "prompt.wav"), mono, sr, subtype="PCM_16")
    meta = {"name": req.name.strip(), "source_name": source.name,
            "duration_seconds": round(seconds, 2), "sample_rate": int(sr),
            "created": int(time.time()), "kind": "reference-audio"}
    (folder / "profile.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**meta, "id": profile_id}


@router.delete("/profiles/{profile_id}")
async def delete_profile(profile_id: str):
    folder = _profile_dir(profile_id)
    if not folder.exists():
        raise HTTPException(404, "Voice profile not found.")
    shutil.rmtree(folder)
    return {"deleted": profile_id}


@router.post("/convert")
async def convert_vocal(req: ConvertRequest):
    source = Path(req.vocal_path).expanduser()
    if not source.is_file():
        raise HTTPException(400, "Vocal stem file not found.")
    if source.suffix.lower() not in {".wav", ".flac", ".aif", ".aiff"}:
        raise HTTPException(400, "Use a WAV, FLAC or AIFF vocal stem.")
    profile = _profile_dir(req.profile_id)
    meta = _read_profile(profile)
    problem = revoice.Converter.available()
    if problem:
        raise HTTPException(503, problem)
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    out = OUTPUTS / f"Codigo31-{job_id}.wav"
    job = {"id": job_id, "status": "queued", "progress": 0, "text": "Waiting for voice engine",
           "error": None, "result": None, "created": time.time()}
    with _jobs_lock:
        _jobs[job_id] = job

    def work():
        try:
            job.update(status="running", progress=5, text="Loading personal voice reference")
            def report(message: str):
                job.update(progress=25, text=message)
            made = revoice.converter.convert(str(source), str(profile / "prompt.wav"), str(out),
                                             req.steps, False, report, lambda: False)
            info = sf.info(made)
            job.update(status="done", progress=100, text="Voice conversion complete",
                       result={"file": made, "seconds": round(info.duration, 2),
                               "profile": meta["name"]})
        except Exception as exc:
            job.update(status="error", error=f"{type(exc).__name__}: {exc}", text="Voice conversion failed")
    threading.Thread(target=work, daemon=True, name=f"c31-voice-{job_id}").start()
    return {"job_id": job_id}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Voice conversion job not found.")
    return {k: v for k, v in job.items() if k != "created"} | {"elapsed": round(time.time() - job["created"], 1)}
