"""Optional, transient Grad-CAM for EfficientNet's full-image logit."""
import time

import torch

from app.ml.preprocessing import preprocess_image_bytes


def explain_image(raw: bytes, registry) -> dict:
    loaded = registry.get("efficientnet_b0")
    if not loaded or loaded.status != "loaded":
        return {"status": "unavailable"}
    start = time.perf_counter()
    model = loaded.model
    image = torch.from_numpy(preprocess_image_bytes(raw)).permute(0, 3, 1, 2)
    # Avoid hooks or .backward() on shared parameters. Only the final feature
    # tensor needs gradients for the linear classifier after average pooling.
    with torch.no_grad():
        features = model.features(image.to(loaded.device))
    with torch.enable_grad():
        features = features.detach().requires_grad_(True)
        logit = model.classifier(model.avgpool(features).flatten(1)).squeeze()
        real = logit.item() > 0
        grad, = torch.autograd.grad(logit if real else -logit, features)
        weights = grad.mean((2, 3), keepdim=True)
        heat = (features.detach() * weights).sum(1).relu()[0]
        peak = heat.max().item()
        if not peak or not torch.isfinite(heat).all():
            return {"status": "flat"}
        return {
            "status": "success",
            "target": "real" if real else "synthetic",
            "values": (heat / peak).cpu().numpy().round(4).tolist(),
            "elapsed_ms": round((time.perf_counter() - start) * 1000, 2),
        }
