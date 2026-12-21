"""Prepare RGB inputs for the v2 models, including native-resolution inference crops."""
import io
import logging

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

IMG_SIZE = (224, 224)


def preprocess_image_bytes(raw: bytes) -> np.ndarray:
    """
    Convert raw image bytes → model-ready numpy array (1, 224, 224, 3).
    Replicates exactly the preprocessing used during training:
      - Resize to 224×224
      - Convert to RGB
      - Normalise pixel values to [0, 1]
      - Add batch dimension

    Returns ndarray of shape (1, 224, 224, 3) and dtype float32.
    """
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    img = img.resize(IMG_SIZE, Image.BILINEAR)
    arr = np.array(img, dtype=np.float32) / 255.0          # (224, 224, 3)
    arr = np.expand_dims(arr, axis=0)                       # (1, 224, 224, 3)
    return arr


def preprocess_multicrop_bytes(raw: bytes) -> np.ndarray:
    """
    Build a multi-view batch (N, 224, 224, 3) float32 in [0, 1]:
      - View 0: Full image resized to 224x224 (global semantics)
      - View 1: Center native-resolution 224x224 crop (preserves raw noise/VAE artifacts)
      - View 2: Secondary native-resolution 224x224 crop (offset quadrant)
    For small images (< 256px on either side), returns only View 0.
    """
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    w, h = img.size
    views = [img.resize(IMG_SIZE, Image.BILINEAR)]
    if w >= 256 and h >= 256:
        cx, cy = (w - 224) // 2, (h - 224) // 2
        views.append(img.crop((cx, cy, cx + 224, cy + 224)))
        qx, qy = max(0, (w - 224) // 4), max(0, (h - 224) // 4)
        views.append(img.crop((qx, qy, qx + 224, qy + 224)))
    arrs = [np.array(v, dtype=np.float32) / 255.0 for v in views]
    return np.stack(arrs, axis=0)


def get_image_dimensions(raw: bytes) -> tuple[int, int]:
    """Returns (width, height) of the original image."""
    img = Image.open(io.BytesIO(raw))
    return img.size  # (width, height)
