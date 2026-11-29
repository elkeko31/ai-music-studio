import asyncio
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi import HTTPException

from api.routes import codigo31_voice as voice


def test_import_profile_stores_local_mono_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "PROFILES", tmp_path / "profiles")
    source = tmp_path / "reference.wav"
    sr = 44100
    t = np.arange(sr * 7, dtype=np.float32) / sr
    sf.write(source, 0.2 * np.sin(2 * np.pi * 220 * t), sr)

    result = asyncio.run(voice.import_profile(voice.ImportProfile(path=str(source), name="Código31")))

    folder = tmp_path / "profiles" / result["id"]
    audio, got_sr = sf.read(folder / "prompt.wav")
    assert result["name"] == "Código31"
    assert result["duration_seconds"] == 7.0
    assert got_sr == sr
    assert audio.ndim == 1
    assert (folder / "profile.json").is_file()


def test_import_profile_rejects_short_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "PROFILES", tmp_path / "profiles")
    source = tmp_path / "short.wav"
    sf.write(source, np.zeros(44100, dtype=np.float32), 44100)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(voice.import_profile(voice.ImportProfile(path=str(source), name="Too short")))
    assert exc.value.status_code == 400


def test_profile_ids_cannot_escape_profile_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "PROFILES", tmp_path / "profiles")
    assert not voice._safe_id("../outside")
    with pytest.raises(HTTPException):
        voice._profile_dir("../outside")

def test_library_scan_and_import_copy_original_without_modifying_it(tmp_path, monkeypatch):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    library_dir = tmp_path / "library"
    monkeypatch.setattr(voice, "LIBRARY", library_dir)
    monkeypatch.setattr(voice, "LIBRARY_INDEX", library_dir / "index.json")
    source = source_dir / "my vocal take.wav"
    sr = 44100
    t = np.arange(sr * 3, dtype=np.float32) / sr
    audio = (0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    sf.write(source, audio, sr)
    before = source.read_bytes()

    scan = asyncio.run(voice.scan_voice_library(voice.ScanLibraryRequest(folder=str(source_dir))))
    assert len(scan["files"]) == 1
    assert scan["files"][0]["usable"] is True
    assert scan["files"][0]["duration_seconds"] == 3.0

    imported = asyncio.run(voice.import_voice_library(voice.ImportLibraryRequest(paths=[str(source), str(source)])))
    assert len(imported["added"]) == 1
    assert len(imported["skipped"]) == 1
    assert imported["skipped"][0]["reason"] == "Already imported"
    copied = imported["added"][0]["path"]
    assert (library_dir / "index.json").is_file()
    with open(copied, "rb") as handle:
        assert handle.read() == before
    assert source.read_bytes() == before

    listed = asyncio.run(voice.list_voice_library())
    assert len(listed["items"]) == 1
    duplicate = asyncio.run(voice.import_voice_library(voice.ImportLibraryRequest(paths=[str(source)])))
    assert not duplicate["added"]
    assert duplicate["skipped"][0]["reason"] == "Already imported"

def test_library_review_requires_clean_solo_for_training_approval(tmp_path, monkeypatch):
    library_dir = tmp_path / "library"
    library_dir.mkdir()
    audio_path = library_dir / "take.wav"
    sf.write(audio_path, np.zeros(44100, dtype=np.float32), 44100)
    monkeypatch.setattr(voice, "LIBRARY", library_dir)
    monkeypatch.setattr(voice, "LIBRARY_INDEX", library_dir / "index.json")
    item_id = "a" * 12
    voice._write_library_index([{
        "id": item_id, "name": "take.wav", "path": str(audio_path),
        "category": "unknown", "review_status": "pending", "notes": ""
    }])

    with pytest.raises(HTTPException) as exc:
        asyncio.run(voice.review_voice_library_item(
            item_id,
            voice.ReviewLibraryRequest(category="double", review_status="approved")
        ))
    assert exc.value.status_code == 400

    saved = asyncio.run(voice.review_voice_library_item(
        item_id,
        voice.ReviewLibraryRequest(category="clean_solo", review_status="approved", notes="Dry lead vocal")
    ))
    assert saved["review_status"] == "approved"
    assert saved["category"] == "clean_solo"
    assert saved["notes"] == "Dry lead vocal"

def test_export_dataset_contains_only_approved_clean_solo_recordings(tmp_path, monkeypatch):
    library_dir = tmp_path / "library"
    library_dir.mkdir()
    clean = library_dir / "clean.wav"
    rejected = library_dir / "rejected.wav"
    sf.write(clean, np.ones(44100, dtype=np.float32) * 0.1, 44100)
    sf.write(rejected, np.ones(44100, dtype=np.float32) * 0.1, 44100)
    monkeypatch.setattr(voice, "LIBRARY", library_dir)
    monkeypatch.setattr(voice, "LIBRARY_INDEX", library_dir / "index.json")
    monkeypatch.setattr(voice, "DATASETS", tmp_path / "datasets")
    voice._write_library_index([
        {"id": "a" * 12, "name": "clean.wav", "path": str(clean), "category": "clean_solo",
         "review_status": "approved", "duration_seconds": 1.0, "sample_rate": 44100,
         "channels": 1, "notes": "", "reviewed": 1},
        {"id": "b" * 12, "name": "rejected.wav", "path": str(rejected), "category": "double",
         "review_status": "approved", "duration_seconds": 1.0, "sample_rate": 44100,
         "channels": 1, "notes": "", "reviewed": 1},
    ])

    result = asyncio.run(voice.export_approved_voice_dataset())
    manifest = __import__("json").loads((tmp_path / "datasets" / Path(result["folder"]).name / "manifest.json").read_text())
    assert result["count"] == 1
    assert result["training_ready"] is False
    assert manifest["items"][0]["name"] == "clean.wav"
    assert manifest["items"][0]["sha256"]
    assert (Path(result["folder"]) / manifest["items"][0]["file"]).is_file()

def test_job_updates_and_reads_use_a_consistent_snapshot(monkeypatch):
    job_id = "c" * 12
    monkeypatch.setitem(voice._jobs, job_id, {
        "id": job_id, "status": "queued", "progress": 0,
        "text": "Waiting", "error": None, "result": None, "created": 1.0
    })

    voice._update_job(job_id, status="running", progress=25, text="Converting")
    snapshot = asyncio.run(voice.get_job(job_id))

    assert snapshot["status"] == "running"
    assert snapshot["progress"] == 25
    assert snapshot["text"] == "Converting"
    assert "created" not in snapshot

    voice._update_job(job_id, progress=50)
    assert snapshot["progress"] == 25

def test_convert_rejects_too_short_source_before_engine_start(tmp_path):
    source = tmp_path / "short_stem.wav"
    sf.write(source, np.ones(22050, dtype=np.float32) * 0.1, 44100)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(voice.convert_vocal(
            voice.ConvertRequest(vocal_path=str(source), profile_id="a" * 12)
        ))
    assert exc.value.status_code == 400
    assert "between 1 second and 10 minutes" in str(exc.value.detail)


def test_cancel_voice_job_sets_worker_event_and_updates_status_text(monkeypatch):
    import threading

    job_id = "d" * 12
    event = threading.Event()
    monkeypatch.setitem(voice._jobs, job_id, {
        "id": job_id, "status": "running", "progress": 25, "text": "Changing voice",
        "error": None, "result": None, "created": 1.0
    })
    monkeypatch.setitem(voice._job_cancel, job_id, event)

    result = asyncio.run(voice.cancel_job(job_id))

    assert result == {"ok": True}
    assert event.is_set()
    assert voice._jobs[job_id]["text"] == "Cancelling conversion"
