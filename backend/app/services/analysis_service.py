"""
Analysis Service — orchestrates the three-stage pipeline and performs
evidence fusion to produce the final assessment.

Pipeline:
  IMAGE → Stage 1 (Provenance) → Stage 2 (Metadata) → Stage 3 (ML Ensemble)
        → Evidence Fusion → Final Assessment
"""
import logging
import asyncio
from concurrent.futures import ThreadPoolExecutor
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from app.ml.ensemble import run_ensemble
from app.ml.model_loader import get_registry
from app.models.analysis import (
    AnalysisDocument,
    EnsembleResult,
    MetadataResult,
    ProvenanceResult,
)
from app.ml.preprocessing import get_image_dimensions
from app.services.metadata_analyzer import analyze_metadata
from app.services.signature_detector import detect_provenance

logger = logging.getLogger(__name__)
# Serialize CPU/GPU work without blocking the API event loop or sharing model gradients.
_inference = ThreadPoolExecutor(max_workers=1, thread_name_prefix="deepguard-inference")


async def run_visual_job(function, *args):
    return await asyncio.get_running_loop().run_in_executor(_inference, function, *args)



# ── Evidence fusion weights ───────────────────────────────────────────────────
# Stage 1 text is unverified. Always run all stages in full mode.
W_METADATA = 0.30
W_ENSEMBLE = 0.70


def _fuse_evidence(
    provenance: Optional[ProvenanceResult],
    metadata: Optional[MetadataResult],
    ensemble: Optional[EnsembleResult],
    mode: str = "all",
) -> tuple[str, float, str, list[str]]:
    """
    Combine stage results into a final assessment.
    Supports modes: 'all', 'provenance', 'metadata', 'ensemble'.
    """
    reasons: list[str] = []

    marker = provenance is not None and provenance.status == "indicator_found"
    if marker:
        reasons.append(f"Unverified AI-related metadata ({provenance.provider}). Text fields can be edited.")
    elif provenance is not None:
        reasons.append(provenance.explanation)
    if mode == "provenance":
        if marker:
            return "suspicious", 0.60, "AI-related text found. Run a full scan to compare visual evidence.", reasons
        return "inconclusive", 0.50, "No conclusive evidence of origin.", reasons

    if mode == "metadata" and metadata is not None:
        if metadata.editing_software:
            sw = metadata.editing_software
            is_ai_sw = any(
                h in sw.lower()
                for h in ["stable diffusion", "midjourney", "dall-e", "openai", "firefly", "imagen", "gemini"]
            )
            if is_ai_sw:
                reasons.append(f"Metadata 'Software' references an AI tool: '{sw}'.")
                return "likely_ai_generated", 0.85, f"Stage 2 Metadata Forensics detected AI tool '{sw}'.", reasons
            reasons.append(f"Metadata indicates editing software was used: '{sw}'.")
            return "suspicious", 0.65, f"Stage 2 Metadata Forensics detected editing software '{sw}'.", reasons
        if metadata.metadata_integrity == "consistent":
            reasons.append(f"Metadata appears consistent with a camera ({metadata.camera_make} {metadata.camera_model}).")
            return "likely_authentic", 0.75, "Stage 2 Metadata Forensics found consistent camera EXIF metadata.", reasons
        reasons.append(metadata.explanation or "Metadata missing or partial.")
        return "inconclusive", 0.50, "Stage 2 Metadata Forensics found missing or partial metadata (INCONCLUSIVE).", reasons

    if mode == "ensemble" and ensemble is not None:
        if not ensemble.models_run:
            return "inconclusive", 0.50, ensemble.explanation, [ensemble.explanation]
        ens = ensemble.ensemble_score
        reasons.append(ensemble.explanation)
        if ensemble.ensemble_label == "likely_fake":
            conf = round(min(0.95, 0.50 + abs(0.5 - ens)), 3)
            return "likely_manipulated", conf, "Stage 3 ML Ensemble assessed image as LIKELY MANIPULATED.", reasons
        if ensemble.ensemble_label == "likely_real":
            conf = round(min(0.95, 0.50 + abs(ens - 0.5)), 3)
            return "likely_authentic", conf, "Stage 3 ML Ensemble assessed image as LIKELY AUTHENTIC.", reasons
        return "inconclusive", 0.50, "Stage 3 ML Ensemble returned borderline signals (INCONCLUSIVE).", reasons

    if not ensemble or not ensemble.models_run:
        reasons.append("No visual detector completed this scan.")
        return "inconclusive", 0.50, "Visual evidence unavailable. Check detector status and retry.", reasons

    fake_signal = 0.0        # 0–1, higher = more evidence of manipulation/AI
    real_signal = 0.0        # 0–1, higher = more evidence of authenticity

    # ── Stage 2 metadata (30% power) ─────────────────────────────────────────
    if metadata is not None:
        if metadata.editing_software:
            sw = metadata.editing_software
            is_ai_sw = any(
                h in sw.lower()
                for h in ["stable diffusion", "midjourney", "dall-e", "openai", "firefly", "imagen", "gemini"]
            )
            if is_ai_sw:
                fake_signal += W_METADATA * 1.0
                reasons.append(f"Metadata 'Software' field references an AI image tool: '{sw}'.")
            else:
                fake_signal += W_METADATA * 0.5
                reasons.append(f"Metadata indicates image editing software was used: '{sw}'.")
        elif metadata.metadata_integrity == "consistent":
            real_signal += W_METADATA * 0.8
            reasons.append(
                f"Metadata appears consistent with a camera-originated image "
                f"({metadata.camera_make} {metadata.camera_model})."
            )
        elif metadata.metadata_integrity == "missing":
            reasons.append("No image metadata was detected (common for shared/re-encoded images).")

    # ── Stage 3 ML ensemble (70% power) ──────────────────────────────────────
    if ensemble is not None and ensemble.models_run > 0:
        # ensemble_score: > 0.5 → real-leaning, < 0.5 → fake-leaning
        ens = ensemble.ensemble_score
        if ens > 0.5:
            real_signal += W_ENSEMBLE * (ens - 0.5) * 2   # up to 0.70
        else:
            fake_signal += W_ENSEMBLE * (0.5 - ens) * 2   # up to 0.70

        if ensemble.ensemble_label == "likely_fake":
            reasons.append(
                f"The ML ensemble ({ensemble.models_run} pattern analyzers) indicates "
                f"manipulated or synthetic image characteristics (ensemble score: {round(ensemble.ensemble_score, 2)})."
            )
        elif ensemble.ensemble_label == "likely_real":
            reasons.append(
                f"The ML ensemble ({ensemble.models_run} pattern analyzers) indicates "
                f"characteristics consistent with real images (ensemble score: {round(ensemble.ensemble_score, 2)})."
            )
        else:
            reasons.append(
                f"The ML ensemble returned mixed or borderline signals "
                f"(ensemble score: {round(ensemble.ensemble_score, 2)})."
            )
    else:
        reasons.append("ML analysis was unavailable — no pattern analyzers ran successfully.")

    # ── Final decision (30% Metadata + 70% ML) ───────────────────────────────
    net = fake_signal - real_signal           # positive → fake, negative → real

    if net > 0.25:
        assessment = "likely_manipulated" if (ensemble and ensemble.ensemble_label == "likely_fake") else "suspicious"
        confidence = min(0.95, 0.50 + net * 0.5)
    elif net < -0.20:
        assessment = "likely_authentic"
        confidence = min(0.95, 0.50 + abs(net) * 0.5)
    elif abs(net) <= 0.10:
        assessment = "inconclusive"
        confidence = 0.50
    else:
        assessment = "suspicious"
        confidence = 0.50 + abs(net) * 0.5

    if marker:
        if ensemble.ensemble_label == "likely_fake" and net > 0.25:
            assessment = "likely_ai_generated"
        else:
            assessment, confidence = "suspicious", 0.55
            reasons.append("The combined evidence does not confirm the AI-related tag.")

    explanation = f"Combined assessment: {assessment.replace('_', ' ')}. Review the evidence below."
    return assessment, round(confidence, 3), explanation, reasons


async def run_full_analysis(
    image_bytes: bytes,
    original_filename: Optional[str],
    user_id: Optional[str],
    api_key_id: Optional[str],
    retention_policy: str,
    model_version: str,
    mode: str = "all",
) -> AnalysisDocument:
    """
    Execute the forensic pipeline for mode ('all' | 'provenance' | 'metadata' | 'ensemble').
    """
    request_id = str(uuid.uuid4())
    start_ms = time.monotonic()
    mode = (mode or "all").lower()
    if mode not in {"all", "provenance", "metadata", "ensemble"}:
        mode = "all"

    logger.info("Analysis started — request_id=%s mode=%s", request_id, mode)

    # ── Image dimensions ─────────────────────────────────────────────────────
    try:
        width, height = get_image_dimensions(image_bytes)
    except Exception:
        width, height = None, None

    provenance: Optional[ProvenanceResult] = None
    metadata: Optional[MetadataResult] = None
    ensemble: Optional[EnsembleResult] = None

    # ── Stage 1 — Provenance ─────────────────────────────────────────────────
    if mode in ("all", "provenance"):
        logger.debug("Stage 1: provenance detection …")
        prov_raw = detect_provenance(image_bytes)
        provenance = ProvenanceResult(**prov_raw)

    # ── Stage 2 — Metadata ───────────────────────────────────────────────────
    if mode in ("all", "metadata"):
        logger.debug("Stage 2: metadata analysis …")
        meta_raw = analyze_metadata(image_bytes)
        metadata = MetadataResult(**meta_raw)

    # ── Stage 3 — ML Ensemble ────────────────────────────────────────────────
    if mode in ("all", "ensemble"):
        logger.debug("Stage 3: ML ensemble …")
        try:
            registry = get_registry()
            ensemble = await run_visual_job(run_ensemble, image_bytes, registry)
        except RuntimeError:
            # Models not loaded (e.g., PyTorch not installed)
            ensemble = EnsembleResult(
                models={},
                ensemble_label="inconclusive",
                ensemble_score=0.5,
                models_run=0,
                models_available=0,
                explanation="ML models are not available.",
            )

    # ── Evidence Fusion ───────────────────────────────────────────────────────
    assessment, confidence, explanation, reasons = _fuse_evidence(
        provenance, metadata, ensemble, mode=mode
    )

    elapsed_ms = int((time.monotonic() - start_ms) * 1000)
    logger.info(
        "Analysis complete — request_id=%s assessment=%s confidence=%.2f elapsed=%dms",
        request_id, assessment, confidence, elapsed_ms,
    )

    return AnalysisDocument(
        request_id=request_id,
        user_id=user_id,
        api_key_id=api_key_id,
        original_filename=original_filename,
        file_size_bytes=len(image_bytes),
        image_width=width,
        image_height=height,
        provenance=provenance,
        metadata=metadata,
        ensemble=ensemble,
        assessment=assessment,
        assessment_confidence=confidence,
        assessment_explanation=explanation,
        assessment_reasons=reasons,
        model_version=model_version,
        processing_time_ms=elapsed_ms,
        status="completed",
        retention_policy=retention_policy,
        created_at=datetime.now(timezone.utc),
    )
