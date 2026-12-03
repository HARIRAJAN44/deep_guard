# DeepGuard — AI-Powered Deepfake & AI-Image Forensic Platform

> **Important:** DeepGuard provides **probabilistic forensic analysis**, not definitive proof.  
> Results combine provenance inspection, EXIF metadata forensics, and a 5-model TensorFlow ensemble.

---

## Screenshots

### Landing Page
![DeepGuard Landing Page](docs/screenshots/deepguard-home.png)

### Sign In & Sign Up (with Email OTP Verification)
| Sign In | Create Account |
| :---: | :---: |
| ![DeepGuard Login](docs/screenshots/deepguard-login.png) | ![DeepGuard Signup](docs/screenshots/deepguard-signup.png) |

---

## Three-Stage Forensic Pipeline

```text
Uploaded Image (JPEG / PNG / WEBP)
        │
        ▼
Stage 1 — Provenance & C2PA Signature Detector (100% priority if found)
        │  Checks PNG caBX (C2PA JUMBF), tEXt/iTXt/zTXt, eXIf,
        │  JPEG APP1/APP11/APP13/COM, EXIF, XMP, and IPTC DigitalSourceType
        ├──▶ Indicator Found ──▶ Immediately flagged: LIKELY AI-GENERATED (100%)
        │
        ▼ (No signature found / stripped)
Stage 2 — Metadata / EXIF Forensics (50% weight)
        │  Inspects Camera Make/Model, DateTimeOriginal, GPS, Software tags
        │
        ▼
Stage 3 — ML Pattern Ensemble (50% weight)
        │  5 pre-loaded TensorFlow/Keras models (224×224 RGB)
        │
        ▼
Evidence Fusion ──▶ Final Assessment + Confidence + Forensic Explanation
```

| Stage | Weight | What It Checks |
| :--- | :--- | :--- |
| **1 — Provenance & C2PA** | **100%** (when found) | PNG `caBX` (C2PA JUMBF), `tEXt`/`iTXt`/`zTXt`, `eXIf`, JPEG `APP11` (JUMBF), XMP/EXIF for `trainedAlgorithmicMedia`, Google Gemini/Imagen, OpenAI/DALL·E, Midjourney, Stable Diffusion, Adobe Firefly, Canva AI, RunwayML, DeepAI |
| **2 — Metadata Forensics** | **50%** (fallback) | EXIF camera consistency (`Make`, `Model`, `DateTimeOriginal`, `GPS`) and `Software` editing/AI tool traces |
| **3 — ML Ensemble** | **50%** (fallback) | 5 binary classifiers: `color_mismatch_model.h5`, `face_shape_model.h5`, `texture_analysis_model.h5`, `eye_blink_model.h5`, `artifact_model.h5` |

---

## Key Features

- **4-Option Analysis Mode Selector**: Choose **Run All Analyses (Stages 1 + 2 + 3)**, **Stage 1 — Provenance & AI Signature**, **Stage 2 — Metadata / EXIF Forensics**, or **Stage 3 — ML Pattern Ensemble** from the dropdown on the Analyze page (`POST /api/v1/analyze/image?mode=all|provenance|metadata|ensemble`).
- **Email OTP Verification (Gmail SMTP + Dev Mode)**: Real 6-digit OTP emails via `smtp.gmail.com:587` (`OTP_DEV_MODE=false`), or console OTP output in dev mode (`OTP_DEV_MODE=true`).
- **Persistent Local Store**: Users, OTPs, API keys, usage statistics, and analysis history persist across restarts in `backend/data/deepguard_store.json`.
- **JWT + API Key Authentication**:
  - Web dashboard: `Authorization: Bearer <jwt_token>`
  - External integrations (e.g., [VeriGram](https://github.com/HARIRAJAN44/verigram)): `Authorization: Bearer dg_...`
- **Configurable Data Retention & Image Previews**:
  - Choose `delete_immediately`, `retain_7d`, `retain_30d`, or `retain_90d` per API key.
  - Retained images are viewable directly in **History** and **Forensic Analysis Report** (`/api/v1/analyze/{request_id}/image`).
- **Cloudflare Tunnel Ready**: Frontend proxies `/api` to `http://127.0.0.1:8000` with `allowedHosts: true` in Vite so both `localhost` and `*.trycloudflare.com` work seamlessly.

---

## Project Structure

```text
deepguard/
├── backend/
│   ├── app/
│   │   ├── api/              # auth, analysis, api_keys, usage, health, users
│   │   ├── db/               # memory_store.py (JSON-persisted store)
│   │   ├── ml/               # model_loader.py, preprocessing.py, ensemble.py
│   │   ├── models/           # Pydantic schemas
│   │   ├── services/         # signature_detector, metadata_analyzer, analysis_service, otp_service, storage_service
│   │   ├── utils/            # security (bcrypt/JWT/OTP), validators, logging
│   │   └── main.py           # FastAPI app + lifespan model loading
│   ├── .env                  # Backend & Gmail SMTP config (gitignored)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── contexts/         # AuthContext, ToastContext
│   │   ├── layouts/          # DashboardLayout
│   │   ├── pages/            # Home, Login, Signup, VerifyOTP, Dashboard, Analyze, Result, History, APIKeys, Docs
│   │   └── services/         # api.ts
│   ├── vite.config.ts
│   └── package.json
└── docs/screenshots/         # README screenshots
```

---

## Quick Start

### Prerequisites
- Python 3.10+ (with TensorFlow 2.16.2)
- Node.js 18+
- Trained `.h5` models in `../../model_train`

### 1. Start Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- API: `http://localhost:8000`
- Swagger Docs: `http://localhost:8000/docs`

### 2. Start Frontend
```powershell
cd frontend
npm install
npm run dev -- --port 5173 --host
```
- Frontend: `http://localhost:5173`

### 3. Optional: Real Gmail OTP Configuration (`backend/.env`)
```env
OTP_DEV_MODE=false
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USE_TLS=true
SMTP_USERNAME=your_email@gmail.com
SMTP_PASSWORD=your_16_char_google_app_password
SMTP_FROM=DeepGuard <your_email@gmail.com>
```

---

---

## Stage 3 Model Architecture & Training (PyTorch v2 Ensemble)

### 1. The 3 Models
All 3 models take a `224×224×3` RGB image and output a logit converted via `sigmoid` (`> 0.50` → Real, `≤ 0.50` → Fake):

- **EfficientNet-B0** (`96.54%` val acc, `16.3 MB`): ImageNet-pretrained `MBConv` + Squeeze-and-Excitation (`SE`) attention backbone with `Dropout(0.3) → Linear(1280, 1)`. Captures multi-scale local texture and lighting cues.
- **ConvNeXt-Tiny** (`95.56%` val acc, `111.3 MB`): ImageNet-pretrained `7×7` depthwise ConvNet with `LayerNorm` and `GELU`, capturing wide-receptive-field structural and semantic inconsistencies.
- **SRM Noise-Residual CNN** (`78.49%` val acc, `1.57 MB`): Fixed `5×5` **Steganalysis Rich Model (`SRMConv2d`)** high-pass filter bank (`clamp([-3, 3])`) followed by 4 `Conv2d + BatchNorm + ReLU + MaxPool` blocks (`3→32→64→128→256`) → `AdaptiveAvgPool2d(1)` → `Dropout(0.3) → Linear(256, 1)`. Isolates high-frequency diffusion/upsampling noise residuals.

### 2. Why This Architecture
| Alternative | Limitation | Our 3-Model Ensemble |
| :--- | :--- | :--- |
| **Plain MLP (`Flatten → Dense`)** | Destroys 2D spatial structure, ~231 MB/model, face-only | `Conv2d`/`MBConv` preserves 2D spatial patterns across all image types |
| **Small Custom CNN from scratch** | Lower accuracy without pretrained features | ImageNet transfer learning reaches `95–96%+` in 8 epochs |
| **Single Model Only** | Vulnerable to unseen generators | Combines 2 diverse spatial backbones + 1 frequency/noise-residual CNN |
| **Heavy CLIP `ViT-L/14`** | ~1.2 GB+ size and slower CPU inference | Fits in 6 GB VRAM (RTX 4050) for training and runs fast in production |

### 3. Dataset & Training Strategy
- **Dataset**: `Rajarshi-Roy-research/Defactify_Image_Dataset` (`7,000` train + `1,734` validation subset pairing MS COCO real photos against SD 2.1, SDXL, SD 3, DALL·E 3, and Midjourney v6).
- **Class Imbalance**: `BCEWithLogitsLoss(pos_weight=2.50)` weights real samples 2.5× to prevent bias toward predicting Fake.
- **Augmentations (`RandomJPEGAndResize`)**: Random JPEG compression (`quality 40–95`) and random downscale/upscale (`0.45–0.90`) so models generalize to WhatsApp photos and screenshots.
- **Training Setup**: PyTorch `2.11.0+cu128` on NVIDIA GeForce RTX 4050 (6 GB) with FP16 mixed precision (`autocast`), `AdamW(lr=2e-4)`, and `CosineAnnealingLR` for 8 epochs.

---

## Tech Stack
- **Backend**: FastAPI, Uvicorn, Pydantic, TensorFlow 2.16.2, Pillow, piexif, NumPy, bcrypt, python-jose
- **Frontend**: React 19, TypeScript, Vite 8, React Router, Recharts, Lucide React
