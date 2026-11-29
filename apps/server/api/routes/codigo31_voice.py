"""Código31 personal singing-voice profiles.

These profiles use Seed-VC's reference-audio (zero-shot) conversion. They are not
fine-tuned models: a clean, dry recording is used as the target voice reference.
"""
from __future__ import annotations

import hashlib
import json
import os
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
from typing import Literal

from services import revoice

router = APIRouter()
HOME = Path.home() / ".ai-music-studio" / "codigo31"
PROFILES = HOME / "voice-profiles"
OUTPUTS = HOME / "converted-vocals"
LIBRARY = HOME / "vocal-library"
LIBRARY_INDEX = LIBRARY / "index.json"
DATASETS = HOME / "voice-datasets"
AUDIO_EXTENSIONS = {".wav", ".flac", ".aif", ".aiff"}
_jobs: dict[str, dict] = {}
_job_cancel: dict[str, threading.Event] = {}
_jobs_lock = threading.Lock()


def _update_job(job_id: str, **changes) -> None:
    """Update a conversion job atomically for concurrent API polling."""
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is not None:
            job.update(changes)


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




class ScanLibraryRequest(BaseModel):
    folder: str


class ImportLibraryRequest(BaseModel):
    paths: list[str] = Field(min_length=1, max_length=300)


class ReviewLibraryRequest(BaseModel):
    category: Literal["clean_solo", "processed_solo", "double", "backing_vocal", "music_bleed", "unknown"]
    review_status: Literal["pending", "approved", "rejected"] = "pending"
    notes: str = Field(default="", max_length=500)


def _audio_summary(path: Path) -> dict:
    try:
        info = sf.info(str(path))
        if info.duration <= 0 or info.samplerate <= 0:
            raise ValueError("Empty or invalid audio")
        peak = 0.0
        clipped = 0
        total = 0
        # Stream in chunks: do not load full-length recordings into RAM.
        for block in sf.blocks(str(path), blocksize=262144, dtype="float32", always_2d=True):
            if not len(block):
                continue
            absolute = np.abs(block)
            peak = max(peak, float(np.max(absolute)))
            clipped += int(np.count_nonzero(absolute >= 0.999))
            total += int(absolute.size)
        return {
            "duration_seconds": round(float(info.duration), 2),
            "sample_rate": int(info.samplerate),
            "channels": int(info.channels),
            "subtype": str(info.subtype),
            "peak": round(peak, 4),
            "clipped_percent": round((clipped / max(1, total)) * 100, 3),
            "size_bytes": int(path.stat().st_size),
            "usable": info.duration >= 2 and peak >= 0.003 and info.samplerate >= 16000,
        }
    except Exception as exc:
        raise ValueError(f"{path.name}: {exc}") from exc


def _read_library_index() -> list[dict]:
    if not LIBRARY_INDEX.is_file():
        return []
    try:
        data = json.loads(LIBRARY_INDEX.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _write_library_index(items: list[dict]) -> None:
    LIBRARY.mkdir(parents=True, exist_ok=True)
    temp = LIBRARY_INDEX.with_suffix(".tmp")
    temp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(LIBRARY_INDEX)


@router.post("/library/scan")
async def scan_voice_library(req: ScanLibraryRequest):
    folder = Path(req.folder).expanduser().resolve()
    if not folder.is_dir():
        raise HTTPException(400, "Choose an existing folder.")
    found = []
    for root, dirs, files in os.walk(folder, followlinks=False):
        dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
        for filename in files:
            path = Path(root) / filename
            if path.suffix.lower() not in AUDIO_EXTENSIONS or path.is_symlink():
                continue
            try:
                resolved = path.resolve()
                resolved.relative_to(folder)
                summary = _audio_summary(resolved)
                found.append({"path": str(resolved), "name": path.name, **summary})
            except (ValueError, OSError):
                continue
            if len(found) >= 300:
                break
        if len(found) >= 300:
            break
    found.sort(key=lambda x: x["name"].lower())
    return {"folder": str(folder), "files": found, "truncated": len(found) >= 300}


@router.post("/library/import")
async def import_voice_library(req: ImportLibraryRequest):
    LIBRARY.mkdir(parents=True, exist_ok=True)
    existing = _read_library_index()
    by_source = {item.get("source_path"): item for item in existing}
    added, skipped = [], []
    for raw in req.paths:
        source = Path(raw).expanduser().resolve()
        if not source.is_file() or source.suffix.lower() not in AUDIO_EXTENSIONS:
            skipped.append({"path": raw, "reason": "Not a supported audio file"})
            continue
        if source.stat().st_size > 2 * 1024 * 1024 * 1024:
            skipped.append({"path": raw, "reason": "File exceeds 2 GB"})
            continue
        if str(source) in by_source:
            skipped.append({"path": raw, "reason": "Already imported"})
            continue
        try:
            summary = _audio_summary(source)
        except ValueError as exc:
            skipped.append({"path": raw, "reason": str(exc)})
            continue
        if not summary["usable"]:
            skipped.append({"path": raw, "reason": "Audio is silent, too short, or has a low sample rate"})
            continue
        item_id = uuid.uuid4().hex[:12]
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", source.stem).strip("._")[:70] or "vocal"
        dest = LIBRARY / f"{safe_name}-{item_id}{source.suffix.lower()}"
        shutil.copy2(source, dest)
        entry = {"id": item_id, "name": source.name, "source_path": str(source),
                 "path": str(dest), "imported": int(time.time()), "category": "unknown",
                 "review_status": "pending", "notes": "", **summary}
        existing.append(entry)
        by_source[str(source)] = entry
        added.append(entry)
    _write_library_index(existing)
    return {"added": added, "skipped": skipped, "total": len(existing), "folder": str(LIBRARY)}


@router.patch("/library/{item_id}")
async def review_voice_library_item(item_id: str, req: ReviewLibraryRequest):
    if not _safe_id(item_id):
        raise HTTPException(400, "Invalid vocal library item ID.")
    items = _read_library_index()
    match = next((item for item in items if item.get("id") == item_id), None)
    if not match or not Path(match.get("path", "")).is_file():
        raise HTTPException(404, "Vocal library item not found.")
    if req.review_status == "approved" and req.category != "clean_solo":
        raise HTTPException(400, "Only recordings classified as clean solo vocals can be approved for training.")
    match["category"] = req.category
    match["review_status"] = req.review_status
    match["notes"] = req.notes.strip()
    match["reviewed"] = int(time.time())
    _write_library_index(items)
    return match



@router.post("/library/export-approved")
async def export_approved_voice_dataset():
    items = _read_library_index()
    approved = [item for item in items
                if item.get("category") == "clean_solo"
                and item.get("review_status") == "approved"
                and Path(item.get("path", "")).is_file()]
    if not approved:
        raise HTTPException(400, "No approved clean solo vocal recordings are ready to export.")
    snapshot_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    folder = DATASETS / f"snapshot-{snapshot_id}"
    folder.mkdir(parents=True, exist_ok=False)
    manifest_items = []
    for item in approved:
        source = Path(item["path"])
        dest = folder / f"{item['id']}{source.suffix.lower()}"
        shutil.copy2(source, dest)
        digest = hashlib.sha256()
        with dest.open("rb") as audio_file:
            for block in iter(lambda: audio_file.read(1024 * 1024), b""):
                digest.update(block)
        manifest_items.append({
            "id": item["id"], "name": item["name"], "file": dest.name,
            "duration_seconds": item["duration_seconds"], "sample_rate": item["sample_rate"],
            "channels": item["channels"], "sha256": digest.hexdigest(),
            "notes": item.get("notes", ""), "reviewed": item.get("reviewed")
        })
    manifest = {
        "project": "Código31", "purpose": "curated clean solo vocal recordings",
        "created": int(time.time()), "count": len(manifest_items),
        "training_ready": False,
        "notice": "Human-curated audio export only. No voice model has been trained.",
        "items": manifest_items
    }
    manifest_path = folder / "manifest.json"
    temp_path = folder / "manifest.tmp"
    temp_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_path.replace(manifest_path)
    return {"folder": str(folder), "manifest": str(manifest_path),
            "count": len(manifest_items), "training_ready": False}


@router.get("/library")
async def list_voice_library():
    items = _read_library_index()
    return {"items": [item for item in items if Path(item.get("path", "")).is_file()],
            "folder": str(LIBRARY)}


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
    source = Path(req.vocal_path).expanduser().resolve()
    if not source.is_file():
        raise HTTPException(400, "Vocal stem file not found.")
    if source.suffix.lower() not in AUDIO_EXTENSIONS:
        raise HTTPException(400, "Use a WAV, FLAC or AIFF vocal stem.")
    if source.stat().st_size > 500 * 1024 * 1024:
        raise HTTPException(400, "The vocal stem is too large (maximum 500 MB).")
    try:
        audio_info = sf.info(str(source))
    except Exception as exc:
        raise HTTPException(400, f"Could not read the vocal stem: {exc}")
    if not 1.0 <= audio_info.duration <= 600:
        raise HTTPException(400, "The vocal stem must be between 1 second and 10 minutes.")
    if not 16000 <= audio_info.samplerate <= 192000 or not 1 <= audio_info.channels <= 2:
        raise HTTPException(400, "Use mono or stereo audio between 16 and 192 kHz.")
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
    cancel_event = threading.Event()
    with _jobs_lock:
        _jobs[job_id] = job
        _job_cancel[job_id] = cancel_event

    def work():
        try:
            _update_job(job_id, status="running", progress=5, text="Loading personal voice reference")
            def report(message: str):
                _update_job(job_id, progress=25, text=message)
            made = revoice.converter.convert(str(source), str(profile / "prompt.wav"), str(out),
                                             req.steps, False, report, cancel_event.is_set)
            if cancel_event.is_set():
                _update_job(job_id, status="cancelled", text="Conversion cancelled")
                return
            info = sf.info(made)
            _update_job(job_id, status="done", progress=100, text="Voice conversion complete",
                        result={"file": made, "seconds": round(info.duration, 2),
                                "profile": meta["name"]})
        except Exception as exc:
            if cancel_event.is_set() or str(exc) == "Cancelled":
                _update_job(job_id, status="cancelled", error=None, text="Conversion cancelled")
            else:
                _update_job(job_id, status="error", error=f"{type(exc).__name__}: {exc}", text="Voice conversion failed")
        finally:
            with _jobs_lock:
                _job_cancel.pop(job_id, None)
    threading.Thread(target=work, daemon=True, name=f"c31-voice-{job_id}").start()
    return {"job_id": job_id}


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str):
    with _jobs_lock:
        job = _jobs.get(job_id)
        cancel_event = _job_cancel.get(job_id)
        if job is None:
            raise HTTPException(404, "Voice conversion job not found.")
        if job["status"] not in ("queued", "running") or cancel_event is None:
            return {"ok": False}
        cancel_event.set()
        job["text"] = "Cancelling conversion"
    return {"ok": True}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    with _jobs_lock:
        current = _jobs.get(job_id)
        job = dict(current) if current is not None else None
    if not job:
        raise HTTPException(404, "Voice conversion job not found.")
    return {k: v for k, v in job.items() if k != "created"} | {"elapsed": round(time.time() - job["created"], 1)}
