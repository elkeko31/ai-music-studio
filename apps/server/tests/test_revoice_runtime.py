import os

from services.revoice import Converter


def test_voice_exchange_requires_its_dedicated_python_environment(monkeypatch):
    monkeypatch.delenv("AMS_SEEDVC_PYTHON", raising=False)
    monkeypatch.delenv("AMS_SEEDVC_DIR", raising=False)
    assert "Voice exchange" in (Converter.available() or "")


def test_voice_exchange_is_available_without_soulx_singer(monkeypatch, tmp_path):
    python = tmp_path / "python.exe"
    python.write_bytes(b"test interpreter placeholder")
    seedvc = tmp_path / "seed-vc"
    (seedvc / "repo").mkdir(parents=True)
    (seedvc / "repo" / "inference.py").write_text("# Seed-VC", encoding="utf-8")
    monkeypatch.setenv("AMS_SEEDVC_PYTHON", str(python))
    monkeypatch.setenv("AMS_SEEDVC_DIR", str(seedvc))
    monkeypatch.delenv("AMS_SINGER_PYTHON", raising=False)
    assert Converter.available() is None
