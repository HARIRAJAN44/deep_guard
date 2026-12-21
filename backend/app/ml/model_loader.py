"""
ML Model Loader — loads the 3 trained PyTorch v2 models ONCE at startup.

Models loaded from model_train_v2:
  1. efficientnet_b0  (EfficientNet-B0 RGB spatial backbone)
  2. convnext_tiny    (ConvNeXt-Tiny 7x7 depthwise ConvNet)
  3. srm_noise_cnn    (Steganalysis Rich Model high-pass noise-residual CNN)

Label convention:
  sigmoid(logit) > 0.5  -> leans toward Real
  sigmoid(logit) <= 0.5 -> leans toward Fake
"""
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np

logger = logging.getLogger(__name__)

MODEL_REGISTRY: list[dict] = [
    {
        "key": "efficientnet_b0",
        "filename": "efficientnet_b0.pt",
        "display_name": "EfficientNet-B0 (Spatial Backbone)",
        "description": (
            "ImageNet-pretrained EfficientNet-B0 (MBConv + Squeeze-and-Excitation) "
            "fine-tuned on diverse real vs. AI-generated images with JPEG/resize robustness."
        ),
    },
    {
        "key": "convnext_tiny",
        "filename": "convnext_tiny.pt",
        "display_name": "ConvNeXt-Tiny (7×7 Depthwise)",
        "description": (
            "Modern 7×7 depthwise ConvNet with LayerNorm fine-tuned to capture "
            "global semantic and structural synthesis inconsistencies."
        ),
    },
    {
        "key": "srm_noise_cnn",
        "filename": "srm_noise_cnn.pt",
        "display_name": "SRM Noise-Residual CNN",
        "description": (
            "Steganalysis Rich Model (SRM) fixed 5×5 high-pass noise-residual CNN "
            "detecting camera sensor noise vs. diffusion/GAN generation artifacts."
        ),
    },
]


@dataclass
class LoadedModel:
    key: str
    display_name: str
    description: str
    model: Any
    input_shape: tuple
    status: str = "loaded"          # loaded | error
    framework: str = "pytorch"
    device: Any = None


@dataclass
class ModelRegistry:
    models: dict[str, LoadedModel] = field(default_factory=dict)
    version: str = "v2"

    def get(self, key: str) -> Optional[LoadedModel]:
        return self.models.get(key)

    def all_keys(self) -> list[str]:
        return list(self.models.keys())

    def health(self) -> dict:
        status = {spec["key"]: "missing" for spec in MODEL_REGISTRY}
        status.update({k: v.status if v.model is not None else "error" for k, v in self.models.items()})
        return status

    def is_any_available(self) -> bool:
        return any(m.status == "loaded" for m in self.models.values())


# ── Singleton registry ────────────────────────────────────────────────────────
_registry: Optional[ModelRegistry] = None


def get_registry() -> ModelRegistry:
    if _registry is None:
        raise RuntimeError("Models not loaded — call load_all_models() first.")
    return _registry


def _build_pytorch_model(arch: str):
    """Instantiate the exact PyTorch architecture matching train_general_models.py."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from torchvision import models

    if arch == "efficientnet_b0":
        m = models.efficientnet_b0(weights=None)
        in_f = m.classifier[1].in_features
        m.classifier = nn.Sequential(nn.Dropout(0.3), nn.Linear(in_f, 1))
        return m

    if arch == "convnext_tiny":
        m = models.convnext_tiny(weights=None)
        in_f = m.classifier[2].in_features
        m.classifier[2] = nn.Linear(in_f, 1)
        return m

    if arch == "srm_noise_cnn":
        class SRMConv2d(nn.Module):
            def __init__(self):
                super().__init__()
                f1 = np.array([[0, 0, 0, 0, 0],
                               [0, -1, 2, -1, 0],
                               [0, 2, -4, 2, 0],
                               [0, -1, 2, -1, 0],
                               [0, 0, 0, 0, 0]], dtype=np.float32) / 4.0
                f2 = np.array([[-1, 2, -2, 2, -1],
                               [2, -6, 8, -6, 2],
                               [-2, 8, -12, 8, -2],
                               [2, -6, 8, -6, 2],
                               [-1, 2, -2, 2, -1]], dtype=np.float32) / 12.0
                f3 = np.array([[0, 0, 0, 0, 0],
                               [0, 0, 0, 0, 0],
                               [0, 1, -2, 1, 0],
                               [0, 0, 0, 0, 0],
                               [0, 0, 0, 0, 0]], dtype=np.float32) / 2.0
                kernels = [np.stack([f, f, f], axis=0) / 3.0 for f in (f1, f2, f3)]
                weight = torch.from_numpy(np.stack(kernels, axis=0))
                self.register_buffer("weight", weight)

            def forward(self, x: torch.Tensor) -> torch.Tensor:
                return torch.clamp(F.conv2d(x, self.weight, padding=2), -3.0, 3.0)

        class SRMNoiseCNN(nn.Module):
            def __init__(self):
                super().__init__()
                self.srm = SRMConv2d()
                self.backbone = models.resnet18(weights=None)
                in_f = self.backbone.fc.in_features
                self.backbone.fc = nn.Sequential(nn.Dropout(0.3), nn.Linear(in_f, 1))

            def forward(self, x: torch.Tensor) -> torch.Tensor:
                noise = self.srm(x)
                return self.backbone(noise).squeeze(1)

        return SRMNoiseCNN()

    raise ValueError(f"Unknown architecture: {arch}")


def load_all_models(model_directory: str | Path) -> ModelRegistry:
    """
    Load the 3 PyTorch v2 models in MODEL_REGISTRY from model_directory.
    Called ONCE at FastAPI startup. Non-blocking failures are tolerated.
    """
    global _registry

    try:
        import torch
    except ImportError as exc:
        logger.error("PyTorch not installed: %s", exc)
        _registry = ModelRegistry(models={}, version="v2")
        return _registry

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model_dir = Path(model_directory)
    loaded: dict[str, LoadedModel] = {}

    for spec in MODEL_REGISTRY:
        key = spec["key"]
        path = model_dir / spec["filename"]

        if not path.exists():
            logger.warning("Model file not found: %s — skipping.", path)
            continue

        try:
            logger.info("Loading PyTorch model '%s' from %s on %s …", spec["display_name"], path, device)
            model = _build_pytorch_model(key)
            ckpt = torch.load(str(path), map_location=device, weights_only=True)
            state_dict = ckpt.get("state_dict", ckpt) if isinstance(ckpt, dict) else ckpt
            model.load_state_dict(state_dict)
            model.to(device)
            model.eval()
            logger.info("  ✓ '%s' loaded", spec["display_name"])
            loaded[key] = LoadedModel(
                key=key,
                display_name=spec["display_name"],
                description=spec["description"],
                model=model,
                input_shape=(None, 3, 224, 224),
                status="loaded",
                framework="pytorch",
                device=device,
            )
        except Exception as exc:
            logger.error("Failed to load model '%s': %s", spec["display_name"], exc)
            loaded[key] = LoadedModel(
                key=key,
                display_name=spec["display_name"],
                description=spec["description"],
                model=None,
                input_shape=(None, 3, 224, 224),
                status="error",
                framework="pytorch",
                device=device,
            )

    _registry = ModelRegistry(models=loaded, version="v2")
    n_ok = sum(1 for m in loaded.values() if m.status == "loaded")
    logger.info("Model loading complete — %d/%d models available.", n_ok, len(MODEL_REGISTRY))
    return _registry
