import pytest

from services import yue2_runtime


def test_yue2_request_builds_a_bounded_cpu_safe_payload():
    payload = yue2_runtime._validate_request({
        "style": "Regional Mexicano, romantic banda",
        "lyrics": "[Verse 1]\\nTe encontré",
        "duration": 120,
        "steps": 16,
    })
    assert payload["style"] == "Regional Mexicano, romantic banda"
    assert payload["duration"] == 120.0
    assert payload["cot"] == "full"
    assert payload["output_format"] == "wav16"
    assert payload["lm_batch_size"] == 1
    assert payload["synth_batch_size"] == 1
    assert payload["semantic_sampling"]["max_tokens"] <= 4500


@pytest.mark.parametrize("payload", [
    {},
    {"lyrics": "x" * (yue2_runtime.MAX_LYRICS_CHARS + 1)},
    {"style": "x" * (yue2_runtime.MAX_STYLE_CHARS + 1)},
    {"style": "Regional", "duration": 181},
    {"style": "Regional", "duration": 10},
    {"style": "Regional", "steps": 33},
    {"style": "Regional", "output_format": "flac"},
])
def test_yue2_rejects_invalid_or_oversized_requests(payload):
    with pytest.raises(ValueError):
        yue2_runtime._validate_request(payload)


def test_yue2_status_never_starts_runtime_and_reports_missing_files(tmp_path, monkeypatch):
    monkeypatch.setattr(yue2_runtime, "EXECUTABLE", tmp_path / "runtime" / "yue-server.exe")
    monkeypatch.setattr(yue2_runtime, "BACKBONE", tmp_path / "models" / "backbone.gguf")
    monkeypatch.setattr(yue2_runtime, "VAE", tmp_path / "models" / "vae.gguf")
    monkeypatch.setattr(yue2_runtime, "_free_ram_gb", lambda: 8.0)
    monkeypatch.setattr(yue2_runtime, "_process", None)

    result = yue2_runtime.status()

    assert result["running"] is False
    assert result["healthy"] is False
    assert result["ready_to_start"] is False
    assert set(result["missing"]) == {"runtime", "backbone", "vae"}


def test_yue2_request_validation_does_not_need_model_installation():
    payload = yue2_runtime._validate_request({"style": "romantic regional mexican"})
    assert payload["duration"] == 180.0
