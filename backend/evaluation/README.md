# External image evaluation

This is a small diagnostic study of v2. It compares model behavior across four sources, including two generators outside the original Defactify export. No checkpoint was retrained. The samples were collected before running the detectors and were not filtered by verdict.

## Source and split

The [manifest](manifest.json) records source URLs, original-file SHA-256 hashes and split membership. Images are excluded from Git. Consult each source for attribution and reuse terms.

| Source | Label | Calibration | Test |
| --- | --- | ---: | ---: |
| [LukasT9 FLUX.1 Dev](https://huggingface.co/datasets/LukasT9/Flux-1-Dev-Images-1k) | AI | 8 | 12 |
| [GPT-Image-1 collection](https://huggingface.co/datasets/a3xrfgb/gpt-image-mega-4k) | AI | 8 | 12 |
| [Wikimedia Commons iPhone 13](https://commons.wikimedia.org/wiki/Category:Taken_with_iPhone_13) | Real | 8 | 12 |
| [Wikimedia Commons Galaxy S22 5G](https://commons.wikimedia.org/wiki/Category:Taken_with_Samsung_Galaxy_S22_5G) | Real | 8 | 12 |

Labels follow the collections and camera categories. They have not been independently authenticated. The 80 file hashes were unique and none matched the 8,734 local Defactify training and validation files. This check cannot rule out related scenes, near-duplicates or overlap with pretraining. The AI originals were PNG and phone photos were JPEG. Format, subject choice and photographer may confound the comparison. Only 48 distinct originals are in the test set. A transformed copy is paired with its original, never a new independent observation.

## Full application outcomes

The app can abstain. Here are the full-scan outcomes on **originals**, including metadata and decision rules.

| Source label | Likely authentic | Inconclusive | Suspicious | Likely manipulated | Likely AI generated |
| --- | ---: | ---: | ---: | ---: | ---: |
| Real | 12 | 5 | 7 | 0 | 0 |
| AI | 0 | 2 | 4 | 18 | 0 |

The 7 suspicious phone photographs deserve investigation. Two generated images were classified as likely authentic after taking a browser screenshot. Avoid treating a score as proof of origin.

## Visual model comparison

For reproducibility the following separate binary test treats AI as positive at **1 − ensemble score ≥ 0.5**. It ignores EXIF and forces a decision even where the application would abstain. ROC-AUC counts tied ranks at half credit. These numbers do not describe the full application's verdicts.

| Test input | Precision | Recall | F1 | ROC-AUC | TN / FP / FN / TP |
| --- | ---: | ---: | ---: | ---: | --- |
| Original | .6154 | 1.0000 | .7619 | .9549 | 9 / 15 / 0 / 24 |
| Chrome screenshot, 1024 × 768, contained on dark background | .6774 | .8750 | .7636 | .8507 | 14 / 10 / 3 / 21 |
| Resized within 1080 × 1080, JPEG quality 65 | .8571 | 1.0000 | .9231 | 1.0000 | 20 / 4 / 0 / 24 |
| Central 75% of each dimension, JPEG quality 95 | .6053 | .9583 | .7419 | .8576 | 9 / 15 / 1 / 23 |
| Contrast × 1.2, JPEG quality 95 | .6316 | 1.0000 | .7742 | .9340 | 10 / 14 / 0 / 24 |

JPEG recompression approximates a sharing pipeline. No third-party messaging service was tested. The [complete results](results.json) include confusion matrices with actual rows and predicted columns, both ordered real then AI.

| Original-image experiment | F1 |
| --- | ---: |
| Global view alone, three models | .8800 |
| Three views, three models | .7619 |
| EfficientNet alone | .7719 |
| ConvNeXt alone | .7500 |
| SRM alone | .7083 |
| Without EfficientNet | .7619 |
| Without ConvNeXt | .7500 |
| Without SRM | .7619 |

The global-only baseline reduced phone false positives from 15 to 4 and missed two generated images. The production crop rule is unchanged pending a larger independent comparison.

## Calibration

A temperature search from 0.5 through 5.0 minimized binary log loss on the 32 calibration originals. The selected temperature of 1.6 increased Brier loss from .1575 to .1714 on the test originals. Lower is better. Scaling is therefore **offline only**. This evaluates the visual ensemble score, not the separate rule-based assessment score.

## Reproduce

Install the backend requirements and the three checkpoints described in the [root README](../../README.md). Install frontend dependencies with npm ci and have Google Chrome available. From the backend directory run

```powershell
.\.venv\Scripts\python.exe -m evaluation.download
node evaluation/screenshots.cjs
.\.venv\Scripts\python.exe -m evaluation.benchmark
```

The downloader checks pinned file hashes and stops if a source changes. The benchmark writes per-file predictions under ignored `data/benchmark/` and refreshes `evaluation/results.json`. Browser rendering, model files and hardware can affect results.
