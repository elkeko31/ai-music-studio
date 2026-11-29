import asyncio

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
