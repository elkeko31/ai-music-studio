"""Local supervisor and HTTP client for the optional YuE2 native runtime.

The runtime is deliberately opt-in: this module never downloads weights, starts a
process on import, or exposes the upstream unauthenticated HTTP server to the LAN.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Any


HOME = Path(os.environ.get("AMS_HOME", Path.home() / ".ai-music-studio"))
YUE2_HOME = Path(os.environ.get("AMS_YUE2_DIR", HOME / "models" / "yue2")).expanduser()
RUNTIME_DIR = YUE2_HOME / "runtime"
MODEL_DIR = YUE2_HOME / "models"
BACKBONE = Path(os.environ.get("AMS_YUE2_MODEL", MODEL_DIR / "YuE2-3B-Q8_0.gguf"))
VAE = Path(os.environ.get("AMS_YUE2_VAE", MODEL_DIR / "YuE2-Vae-F32.gguf"))
EXECUTABLE = Path(os.environ.get("AMS_YUE2_SERVER", RUNTIME_DIR / "yue-server.exe"))
HOST = "127.0.0.1"
PORT = int(os.environ.get("AMS_YUE2_PORT", "38766"))
BASE_URL = f"http://{HOST}:{PORT}"
MIN_FREE_RAM_GB = 6.0
MAX_DURATION_SECONDS = 180
MAX_LYRICS_CHARS = 16000
MAX_STYLE_CHARS = 2000

_lock = threading.RLock()
_process: subprocess.Popen | None = None
_log_lines: list[str] = []
_jobs: dict[str, dict[str, Any]] = {}
_output_dir = HOME / "yue2-output"


class Yue2Error(RuntimeError):
    pass


def _free_ram_gb() -> float | None:
    if os.name == "nt":
        try:
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return status.ullAvailPhys / (1024 ** 3)
        except Exception:
            pass
    try:
        import psutil
        return psutil.virtual_memory().available / (1024 ** 3)
    except Exception:
        return None


def _paths() -> dict[str, str]:
    return {
        "runtime": str(EXECUTABLE),
        "backbone": str(BACKBONE),
        "vae": str(VAE),
        "models_folder": str(MODEL_DIR),
    }


def status() -> dict[str, Any]:
    with _lock:
        proc = _process
        running = bool(proc and proc.poll() is None)
        logs = list(_log_lines[-30:])
    free = _free_ram_gb()
    missing = [key for key, path in (("runtime", EXECUTABLE), ("backbone", BACKBONE), ("vae", VAE))
               if not path.is_file()]
    upstream = None
    if running:
        try:
            upstream = _request("GET", "/health", timeout=2)
        except Exception as exc:
            upstream = {"error": str(exc)}
    return {
        "engine": "yue2",
        "running": running,
        "healthy": bool(isinstance(upstream, dict) and upstream.get("status") == "ok"),
        "device": "CPU",
        "host": HOST,
        "port": PORT,
        "free_ram_gb": round(free, 2) if free is not None else None,
        "minimum_free_ram_gb": MIN_FREE_RAM_GB,
        "missing": missing,
        "ready_to_start": not missing and free is not None and free >= MIN_FREE_RAM_GB,
        "paths": _paths(),
        "logs": logs,
        "note": "CPU mode is the safe first test on integrated Radeon graphics; generation may be very slow.",
    }


def _request(method: str, path: str, payload: dict | None = None, timeout: float = 15,
             body: bytes | None = None, content_type: str | None = None):
    headers = {}
    data = body
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read()
            if "multipart/" in response.headers.get("Content-Type", ""):
                return raw, response.headers.get("Content-Type", "")
            if not raw:
                return {}
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        try:
            detail = json.loads(detail).get("error", detail)
        except Exception:
            pass
        raise Yue2Error(f"YuE2 HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise Yue2Error(f"YuE2 server is not responding: {exc}") from exc


def start() -> dict:
    global _process
    with _lock:
        if _process and _process.poll() is None:
            return status()
        missing = [str(p) for p in (EXECUTABLE, BACKBONE, VAE) if not p.is_file()]
        if missing:
            raise Yue2Error("YuE2 files are missing: " + "; ".join(missing))
        free = _free_ram_gb()
        if free is None:
            raise Yue2Error("Could not measure available system RAM. YuE2 will not start without a memory safety check.")
        if free < MIN_FREE_RAM_GB:
            raise Yue2Error(f"Only {free:.1f} GB RAM is free. YuE2 requires at least {MIN_FREE_RAM_GB:.0f} GB free before loading.")
        command = [
            str(EXECUTABLE), "--model", str(BACKBONE), "--vae", str(VAE),
            "--device", "CPU", "--host", HOST, "--port", str(PORT),
            "--max-batch", "1", "--max-seq", "8192",
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            _process = subprocess.Popen(
                command, cwd=str(RUNTIME_DIR if RUNTIME_DIR.is_dir() else EXECUTABLE.parent),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=creationflags,
            )
        except OSError as exc:
            _process = None
            raise Yue2Error(f"Could not start YuE2: {exc}") from exc
        threading.Thread(target=_read_logs, args=(_process,), daemon=True, name="codigo31-yue2-logs").start()
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if _process and _process.poll() is not None:
            raise Yue2Error("YuE2 exited during startup. Check the YuE2 log.")
        try:
            if _request("GET", "/health", timeout=1).get("status") == "ok":
                return status()
        except Exception:
            time.sleep(0.4)
    stop()
    raise Yue2Error("YuE2 did not become healthy within 20 seconds.")


def _read_logs(proc: subprocess.Popen) -> None:
    if proc.stdout is None:
        return
    for line in proc.stdout:
        with _lock:
            _log_lines.append(line.rstrip()[:1000])
            del _log_lines[:-200]


def stop() -> dict:
    global _process
    with _lock:
        proc = _process
        _process = None
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)
    return {"stopped": True}


def _validate_request(req: dict) -> dict:
    style = str(req.get("style", "")).strip()
    lyrics = str(req.get("lyrics", "")).strip()
    if not style and not lyrics:
        raise ValueError("Write a style description or lyrics before generating.")
    if len(style) > MAX_STYLE_CHARS or len(lyrics) > MAX_LYRICS_CHARS:
        raise ValueError("Style or lyrics exceed the allowed length.")
    duration = int(req.get("duration", 180))
    if not 15 <= duration <= MAX_DURATION_SECONDS:
        raise ValueError(f"Duration must be between 15 and {MAX_DURATION_SECONDS} seconds for the first CPU integration.")
    steps = int(req.get("steps", 16))
    if not 1 <= steps <= 32:
        raise ValueError("Steps must be between 1 and 32.")
    fmt = str(req.get("output_format", "wav16")).lower()
    if fmt not in ("wav16", "wav24", "mp3"):
        raise ValueError("Output format must be wav16, wav24, or mp3.")
    return {
        "style": style, "lyrics": lyrics, "abc": str(req.get("abc", "")),
        "cot": "full", "duration": float(duration),
        "lm_seed": int(req.get("lm_seed", -1)), "seed": int(req.get("seed", -1)),
        "steps": steps, "lm_batch_size": 1, "synth_batch_size": 1,
        "cfg_scale": float(req.get("cfg_scale", -1.0)),
        "peak_clip": 10, "output_format": fmt, "mp3_bitrate": 192,
        "abc_sampling": {"temperature": 0.7, "top_p": 0.9, "top_k": 30,
                         "repetition_penalty": 1.005, "penalty_window": 100,
                         "min_tokens": 32, "max_tokens": 4096},
        "semantic_sampling": {"temperature": 1.0, "top_p": 0.95, "top_k": 100,
                              "repetition_penalty": 1.2, "penalty_window": 50,
                              "min_tokens": 200, "max_tokens": 4500},
    }


def submit(req: dict) -> dict:
    if not status()["healthy"]:
        raise Yue2Error("Start the YuE2 engine first.")
    request = _validate_request(req)
    result = _request("POST", "/synth", payload=request, timeout=30)
    remote_id = str(result.get("id", ""))
    if not remote_id:
        raise Yue2Error("YuE2 did not return a job ID.")
    job_id = uuid.uuid4().hex[:12]
    with _lock:
        _jobs[job_id] = {"id": job_id, "remote_id": remote_id, "status": "queued",
                         "created": time.time(), "result": None, "error": None}
    return {"job_id": job_id}


def _save_multipart(raw: bytes, content_type: str, job_id: str) -> dict:
    message = BytesParser(policy=policy.default).parsebytes(
        b"Content-Type: " + content_type.encode("ascii") + b"\r\nMIME-Version: 1.0\r\n\r\n" + raw
    )
    if not message.is_multipart():
        raise Yue2Error("YuE2 returned an invalid audio result.")
    _output_dir.mkdir(parents=True, exist_ok=True)
    audio_path = None
    score = ""
    replay = {}
    for part in message.iter_parts():
        data = part.get_payload(decode=True) or b""
        media = part.get_content_type()
        if media == "application/json":
            try:
                value = json.loads(data.decode("utf-8"))
                if isinstance(value, dict):
                    replay = value
                    score = str(value.get("abc", "") or "")
            except Exception:
                pass
        elif media in ("audio/wav", "audio/mpeg", "audio/mp3"):
            ext = ".mp3" if media in ("audio/mpeg", "audio/mp3") else ".wav"
            audio_path = _output_dir / f"Codigo31-YuE2-{job_id}{ext}"
            audio_path.write_bytes(data)
    if not audio_path or not audio_path.is_file() or audio_path.stat().st_size < 1024:
        raise Yue2Error("YuE2 finished but did not return a valid audio file.")
    return {"file": str(audio_path), "format": audio_path.suffix.lstrip("."),
            "score": score, "replay_request": replay}


def get_job(job_id: str) -> dict:
    with _lock:
        job = dict(_jobs.get(job_id) or {})
    if not job:
        raise Yue2Error("YuE2 job not found.")
    if job["status"] in ("done", "error", "cancelled"):
        return {k: v for k, v in job.items() if k not in ("remote_id", "created")}
    remote_id = job["remote_id"]
    remote = _request("GET", "/job?id=" + urllib.parse.quote(remote_id), timeout=10)
    remote_status = str(remote.get("status", "running")).lower()
    if remote_status in ("failed", "error"):
        job.update(status="error", error=str(remote.get("error", "YuE2 generation failed.")))
    elif remote_status == "cancelled":
        job.update(status="cancelled")
    elif remote_status == "done":
        raw, content_type = _request("GET", "/job?id=" + urllib.parse.quote(remote_id) + "&result=1", timeout=60)
        job.update(status="done", result=_save_multipart(raw, content_type, job_id))
    else:
        job.update(status="running", progress=remote.get("progress", 0))
    with _lock:
        _jobs[job_id].update(job)
    return {k: v for k, v in job.items() if k not in ("remote_id", "created")}


def cancel(job_id: str) -> dict:
    with _lock:
        job = _jobs.get(job_id)
    if not job:
        raise Yue2Error("YuE2 job not found.")
    _request("POST", "/job?id=" + urllib.parse.quote(job["remote_id"]) + "&cancel=1", timeout=10)
    with _lock:
        job["status"] = "cancelled"
    return {"ok": True}
