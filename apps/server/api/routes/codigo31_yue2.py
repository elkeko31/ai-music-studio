"""Código31 YuE2 full-song generation API (optional native runtime)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services import yue2_runtime

router = APIRouter()


class GenerateRequest(BaseModel):
    style: str = Field(default="", max_length=2000)
    lyrics: str = Field(default="", max_length=16000)
    duration: int = Field(default=180, ge=15, le=180)
    steps: int = Field(default=16, ge=1, le=32)
    output_format: str = Field(default="wav16")
    seed: int = -1
    lm_seed: int = -1
    cfg_scale: float = -1.0
    abc: str = ""


def _http_error(exc: Exception):
    raise HTTPException(status_code=503, detail=str(exc))


@router.get("/status")
async def status():
    return yue2_runtime.status()


@router.post("/start")
async def start():
    try:
        return yue2_runtime.start()
    except Exception as exc:
        _http_error(exc)


@router.post("/stop")
async def stop():
    return yue2_runtime.stop()


@router.post("/generate")
async def generate(req: GenerateRequest):
    try:
        return yue2_runtime.submit(req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        _http_error(exc)


@router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    try:
        return yue2_runtime.get_job(job_id)
    except Exception as exc:
        _http_error(exc)


@router.post("/jobs/{job_id}/cancel")
async def cancel(job_id: str):
    try:
        return yue2_runtime.cancel(job_id)
    except Exception as exc:
        _http_error(exc)
