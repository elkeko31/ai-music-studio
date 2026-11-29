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


def test_cancel_stops_seedvc_worker_immediately(monkeypatch):
    import pytest

    class FakeStdin:
        def write(self, _value):
            pass

        def flush(self):
            pass

    class FakeStdout:
        def __iter__(self):
            return iter(())

    class FakeProcess:
        def __init__(self):
            self.stdin = FakeStdin()
            self.stdout = FakeStdout()
            self.killed = False

        def poll(self):
            return None

        def kill(self):
            self.killed = True

    converter = Converter()
    process = FakeProcess()
    import queue
    converter.proc = process
    converter.messages = queue.Queue()
    monkeypatch.setattr(converter, "_start", lambda *_args: None)
    checks = iter([False, False, True])

    with pytest.raises(RuntimeError, match="Cancelled"):
        converter.convert("source.wav", "target.wav", "out.wav", 25, False, lambda _s: None, lambda: next(checks, True))

    assert process.killed
    assert converter.proc is None
