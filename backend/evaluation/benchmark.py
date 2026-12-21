"""From backend/: python -m evaluation.benchmark. Images stay local."""
import asyncio
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageOps
import torch

from app.config import get_settings
from app.ml.model_loader import load_all_models
from app.services.analysis_service import run_full_analysis

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "benchmark"


def variants(item):
    path = DATA / item["file"]
    original = path.read_bytes()
    assert sha256(original).hexdigest() == item["sha256"]
    yield "original", original
    if item["split"] == "calibration":
        return
    yield "screenshot", Path(str(path) + ".png").read_bytes()
    with Image.open(path) as image:
        rgb = ImageOps.exif_transpose(image).convert("RGB")
    w, h = rgb.size
    cropped = rgb.crop((w//8, h//8, w-w//8, h-h//8))
    for name, view, quality in [
        ("recompressed", ImageOps.contain(rgb, (1080, 1080)), 65),
        ("cropped", cropped, 95),
        ("contrast", ImageEnhance.Contrast(rgb).enhance(1.2), 95),
    ]:
        buf = BytesIO()
        view.save(buf, "JPEG", quality=quality)
        yield name, buf.getvalue()


def metrics(labels, scores):
    """Positive class is AI. Ties contribute half a pair to ROC-AUC."""
    y, s = np.asarray(labels, bool), np.asarray(scores, float)
    pred = s >= 0.5
    tp, fp, fn, tn = [int(x.sum()) for x in (pred & y, pred & ~y, ~pred & y, ~pred & ~y)]
    diff = s[y, None] - s[~y]
    def ratio(a, b):
        return round(a / b, 4) if b else None
    return dict(matrix=[[tn, fp], [fn, tp]], precision=ratio(tp, tp+fp),
                recall=ratio(tp, tp+fn), f1=ratio(2*tp, 2*tp+fp+fn),
                auc=ratio((diff > 0).sum() + 0.5*(diff == 0).sum(), diff.size),
                brier=round(float(np.mean((s-y.astype(float))**2)), 4))


def scaled(scores, temperature):
    p = np.clip(scores, 1e-6, 1-1e-6)
    return 1/(1 + np.exp(-np.log(p/(1-p))/temperature))


def summarize(rows):
    calibration = [r for r in rows if r["split"] == "calibration"]
    labels = np.array([r["ai"] for r in calibration])
    raw = [r["ensemble"] for r in calibration]
    def loss(t):
        p = scaled(raw, t)
        return -np.log(np.where(labels, p, 1-p)).mean()
    temp = float(min(np.linspace(0.5, 5, 91), key=loss))
    result = {"temperature": temp, "variants": {}}
    for name in sorted({r["variant"] for r in rows}):
        test = [r for r in rows if r["split"] == "test" and r["variant"] == name]
        y = [r["ai"] for r in test]
        out = result["variants"][name] = {}
        for key in ("ensemble", "global", "efficientnet_b0", "convnext_tiny", "srm_noise_cnn"):
            out[key] = metrics(y, [r[key] for r in test])
        models = ("efficientnet_b0", "convnext_tiny", "srm_noise_cnn")
        for excluded in models:
            out["without_" + excluded] = metrics(y, [
                np.mean([r[k] for k in models if k != excluded]) for r in test
            ])
        out["scaled"] = metrics(y, scaled([r["ensemble"] for r in test], temp))
        out["verdicts"] = {source: dict(Counter(r["verdict"] for r in test if r["source"] == source))
                           for source in sorted({r["source"] for r in test})}
    return result


async def main():
    torch.set_num_threads(4)
    manifest = json.loads((HERE/"manifest.json").read_text())
    assert len({r["sha256"] for r in manifest}) == len(manifest)
    assert Counter((r["source"], r["split"]) for r in manifest) == {
        (source, split): count for source in ("gpt", "flux", "samsung", "iphone")
        for split, count in [("calibration", 8), ("test", 12)]
    }
    registry = load_all_models(get_settings().model_dir)
    assert len(registry.models) == 3 and all(v == "loaded" for v in registry.health().values())
    global_scores = []
    def record_global(module, inputs, output):
        global_scores.append(float(torch.sigmoid(output.flatten()[0])))
    for model in registry.models.values():
        model.model.register_forward_hook(record_global)
    rows = []
    for i, item in enumerate(manifest):
        for name, image in variants(item):
            global_scores.clear()
            doc = await run_full_analysis(image, None, None, None, "delete_immediately", registry.version)
            ens = doc.ensemble
            assert ens.models_run == len(global_scores) == 3
            rows.append({"file":item["file"], "source":item["source"], "ai":item["ai"],
                         "split":item["split"], "variant":name, "verdict":doc.assessment,
                         "global":1-float(np.mean(global_scores)), "ensemble":1-ens.ensemble_score,
                         **{k:1-v.score for k,v in ens.models.items()}})
        print(i+1, item["source"], flush=True)
    (DATA/"predictions.json").write_text(json.dumps(rows, indent=2))
    (HERE/"results.json").write_text(json.dumps(summarize(rows), indent=2)+"\n")


if __name__ == "__main__":
    asyncio.run(main())
