from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import UUID
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import torch
from fastapi import HTTPException
from PIL import Image, PngImagePlugin
from pydantic import ValidationError

from app.api.health import health
from app.db import memory_store
from app.ml.model_loader import LoadedModel, ModelRegistry
from app.ml.gradcam import explain_image
from app.models.api_key import APIKeyCreate
from app.services import storage_service as storage
from app.services.analysis_service import run_full_analysis
from app.services.api_key_service import reset_quota_if_due, reserve_analysis, record_api_key_result
from app.services.signature_detector import detect_provenance
from evaluation.benchmark import metrics


def png(tag):
    buf = BytesIO()
    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", tag)
    Image.new("RGB", (320, 320), "white").save(buf, "PNG", pnginfo=info)
    return buf.getvalue()


def detector(model):
    return LoadedModel("efficientnet_b0", "test", "", model, (3, 224, 224))


@pytest.mark.parametrize("tag", ["Content Credentials", "C2PA", "Google LLC", "imagenation"])
def test_generic_strings_do_not_decide(tag):
    assert detect_provenance(png(tag))["status"] == "no_indicator_found"


@pytest.mark.asyncio
@pytest.mark.parametrize("logit,expected", [(-4., "likely_ai_generated"), (4., "suspicious")])
async def test_marker_still_runs_models_and_handles_conflict(logit, expected):
    def predict(x):
        assert x.shape == (3, 3, 224, 224)
        return torch.full((3, 1), logit)
    reg = ModelRegistry({"efficientnet_b0": detector(predict)})
    with patch("app.services.analysis_service.get_registry", return_value=reg):
        doc = await run_full_analysis(png("AI-generated"), None, None, None, "delete_immediately", "v2")
    assert doc.metadata and doc.ensemble.views == 3
    assert doc.ensemble.models_run == 1 and doc.ensemble.models_available == 3
    assert doc.ensemble.models["efficientnet_b0"].inference_ms >= 0
    assert doc.assessment == expected and doc.assessment_confidence < 1


@pytest.mark.asyncio
async def test_missing_weights_degrade_health_and_verdict():
    registry = ModelRegistry()
    with patch("app.ml.model_loader.get_registry", return_value=registry):
        state = await health()
    assert state["status"] == "degraded" and list(state["models"].values()) == ["missing"] * 3
    with patch("app.services.analysis_service.get_registry", return_value=registry):
        doc = await run_full_analysis(png("midjourney"), None, None, None, "delete_immediately", "v2")
    assert doc.assessment == "inconclusive" and doc.ensemble.models_run == 0


def test_cam_no_parameter_gradients():
    model = SimpleNamespace(features=torch.nn.AdaptiveAvgPool2d(7),
                            avgpool=torch.nn.AdaptiveAvgPool2d(1),
                            classifier=torch.nn.Linear(3, 1, bias=False))
    torch.nn.init.ones_(model.classifier.weight)
    cam = explain_image(png(""), ModelRegistry({"efficientnet_b0": detector(model)}))
    assert cam["target"] == "real" and len(cam["values"]) == 7
    assert model.classifier.weight.grad is None


@pytest.mark.asyncio
async def test_retention_policy_and_expiry_boundary(tmp_path, monkeypatch):
    rows = {}
    monkeypatch.setattr(memory_store, "analyses", rows)
    monkeypatch.setattr(memory_store, "_save_store", lambda: None)
    monkeypatch.setattr(storage, "get_settings", lambda: SimpleNamespace(storage_type="local", upload_dir=tmp_path))
    now = datetime.now(timezone.utc)
    for period in [7, 30, 90]:
        key = str(period)
        file_id = str(UUID(int=period))
        (tmp_path / (file_id+".jpg")).write_bytes(b"x")
        rows[key] = dict(created_at=now-timedelta(days=30), storage_path=file_id, retention_policy=f"retain_{period}d")
    assert storage.retained_path(rows["30"]) is None
    assert storage.retained_path(rows["90"])
    assert await storage.cleanup_expired_files() == 2
    assert not (tmp_path / f"{UUID(int=30)}.jpg").exists() and rows["30"]["storage_path"] is None
    assert (tmp_path / f"{UUID(int=90)}.jpg").exists()
    assert await storage.cleanup_expired_files() == 0
    with pytest.raises(ValidationError):
        APIKeyCreate(name="test", retention="forever")


@pytest.mark.asyncio
async def test_quota_rollover_and_reservation(monkeypatch):
    now = datetime.now(timezone.utc)
    row = dict(id="k", status="active", created_at=now-timedelta(days=100),
               monthly_limit=1, requests_this_month=1, failed_requests=0)
    monkeypatch.setattr(memory_store, "api_keys", {"k":row})
    monkeypatch.setattr(memory_store, "_save_store", lambda: None)
    reserve_analysis("k")
    with pytest.raises(HTTPException) as err:
        reserve_analysis("k")
    assert err.value.status_code == 429
    await record_api_key_result("k", False)
    assert row["requests_this_month"] == row["failed_requests"] == 1
    reset_quota_if_due(row, now+timedelta(days=32))
    assert row["requests_this_month"] == 0


def test_metrics_include_ties():
    scores = metrics([False, False, True, True], [.1,.5,.5,.9])
    assert scores["matrix"] == [[1,1],[0,2]]
    assert scores["auc"] == .875 and scores["f1"] == .8
