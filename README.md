# DeepGuard

DeepGuard checks still images for signs of AI generation or editing. It shows the evidence behind each assessment so you can distinguish a metadata match from a model prediction.

![DeepGuard homepage with a coastal portrait and three selectable examples](docs/screenshots/deepguard-home.png)

## Try it

Choose a photograph on the homepage and select **See sample report**. The four examples are AI-generated. Their saved reports work without the API and include an inconclusive result.

For a live scan, sign in, open **Analyze**, and choose a JPEG, PNG or WebP file up to 10 MiB. Use **Run All Analyses** for the combined assessment, or isolate provenance, metadata or the model ensemble. The dashboard includes analysis history, API key management and usage filters.

| Select an image and mode | Inspect a saved example |
| --- | --- |
| ![Upload preview with analysis mode selector](docs/screenshots/deepguard-upload.png) | ![Coastal portrait sample report with three model scores](docs/screenshots/deepguard-report.png) |

<details>
<summary>Sign-in and registration screens</summary>

| Sign in | Create an account |
| --- | --- |
| ![Sign in](docs/screenshots/deepguard-login.png) | ![Create an account](docs/screenshots/deepguard-signup.png) |

</details>

## How to read a result

1. **Provenance.** The scanner searches embedded text and container metadata for generator names and content-credential markers. Generic Content Credentials and C2PA text alone do not count as AI evidence. An AI marker alone raises suspicion. Full scans continue through metadata and all available visual detectors.
2. **Metadata.** The scanner checks EXIF camera details, timestamps and software tags. Missing EXIF is neutral. An editing tool can raise suspicion even on a genuine photo. This stage does not end a full scan.
3. **Visual analysis.** EfficientNet-B0 and ConvNeXt-Tiny examine RGB images. An SRM filter bank and ResNet-18 examine noise residuals. Each model sees a 224 × 224 RGB view. When both dimensions are at least 256 pixels, the model also receives two native-resolution crops. Its score averages the full view and the lowest crop score.

The ensemble averages successful model scores. Below 0.35 leans fake, above 0.65 leans real, and the middle range is inconclusive. The [decision rules](backend/app/services/analysis_service.py) scale metadata evidence by 30% and visual evidence by 70% before comparing the signals. An AI-related tag needs supporting visual and combined evidence for an AI-generated verdict. Conflicting evidence is flagged for review. Full scans with zero successful models return inconclusive.

**Interpret results cautiously.** DeepGuard inspects text and does not verify cryptographic signatures. The API retains the field `assessment_confidence` for compatibility. It is a heuristic evidence score. Older saved reports may contain the previous 100% text-match verdict. Rescan the original file to apply the current rules.

## Detector status and explanations

The upload page checks model availability every 30 seconds. Stage 3 of the report lists completed models, input views and measured inference times. Full scans include pixel analysis even if a generator tag is present. A dedicated inference thread keeps the API event loop available. Processing time includes queueing and excludes the optional explanation.

Choose **Show EfficientNet Grad-CAM** in full or ensemble mode to see the regions supporting EfficientNet's full-image prediction. The API accepts `explain=true` on the analysis endpoint. The map is returned with the initial response and omitted from server-side history. Moving the overlay slider reveals the underlying image. This is a single model's visual explanation. It cannot locate forged pixels or describe the entire ensemble.

![Grad-CAM from the coastal sample with an adjustable overlay](docs/screenshots/deepguard-gradcam.png)

## External evaluation

We used 32 calibration images and 48 separate test originals from two phone categories and two newer AI collections. The full scan marked 18 of 24 generated originals likely manipulated. Among 24 phone photos, 12 were likely authentic, 7 suspicious and 5 inconclusive. Two generated screenshots passed as likely authentic. These small diagnostic samples do not establish real-world accuracy.

The [evaluation report](backend/evaluation/README.md) includes sources, limitations, precision, recall, F1, ROC-AUC, confusion matrices, model ablations, a full-image baseline, browser screenshots and editing tests. Temperature scaling increased held-out Brier loss, so the production scores remain uncalibrated.

## Run locally

The React and TypeScript frontend uses Vite. The Python API uses FastAPI, Pillow, piexif, PyTorch and torchvision. The following commands use PowerShell from the repository root. The local development setup uses Python 3.10 and Node.js 22.22.

### 1. Prepare the model files

Weights and training data are excluded from Git. Obtain trusted v2 checkpoints separately. Set `MODEL_DIRECTORY` in `backend/.env` to their absolute directory or use this default layout.

```text
workspace/
├── deep_guard/                 # this repository
│   ├── backend/
│   └── frontend/
└── model_train_v2/
    ├── efficientnet_b0.pt
    ├── convnext_tiny.pt
    └── srm_noise_cnn.pt
```

You can preview the interface and saved examples without weights. Live visual analysis requires the checkpoints.

### 2. Start the API

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) {
    $secret = .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
    (Get-Content .env.example) -replace '^JWT_SECRET=$', "JWT_SECRET=$secret" | Set-Content .env -Encoding ascii
}
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [API health](http://127.0.0.1:8000/api/v1/health/). Confirm that **all three** model names appear with `loaded`. Missing or failed checkpoints produce a degraded status. Restart the API after adding weights.

The example configuration prints verification codes to the API terminal for local development. For shared environments configure SMTP, switch `OTP_DEV_MODE` off and use a private JWT secret. Never commit a populated environment file.

### 3. Start the frontend in another terminal

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open [DeepGuard](http://localhost:5173/deep_guard/). Vite forwards `/api` to port 8000. Routes use hash navigation under the `/deep_guard/` base path.

## API example

Create a key in **API keys** and supply it through the `DEEPGUARD_API_KEY` environment variable. See [interactive API documentation](http://127.0.0.1:8000/docs) for request and response schemas.

```powershell
curl.exe -H "Authorization: Bearer $env:DEEPGUARD_API_KEY" -F "file=@photo.jpg" "http://127.0.0.1:8000/api/v1/analyze/image?mode=all"
```

The other modes are `provenance`, `metadata` and `ensemble`. The response includes a request ID, assessment, reasons, stage information and processing time.

## Storage and deployment

- [Local persistence](backend/app/db/memory_store.py) stores accounts, OTP records, API key records, reports and usage in `backend/data/deepguard_store.json`. Use one API process. MySQL is not required for the active store.
- Browser scans normally avoid saving the uploaded file. Report data can still persist. API keys can request image retention. Access expires after 7, 30 or 90 days according to the policy captured at upload. Cleanup runs at startup and periodically thereafter. API analysis attempts count against the per-key quota, including failed attempts. The first request each UTC month resets the monthly count.
- [GitHub Pages](.github/workflows/deploy.yml) publishes the static frontend only. Live sign-in and scans need a running API. For separate hosting, set the GitHub Actions repository variable `VITE_API_URL` to the HTTPS API address ending in `/api/v1` and add the frontend origin to the API's `CORS_ORIGINS`. Keep credentials out of frontend build variables.

## Checks

From the repository root, after installing both sets of dependencies, run

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Pop-Location
Push-Location frontend
npm run build
npm run lint
npm test
Pop-Location
```

The [checks workflow](.github/workflows/checks.yml) runs the API tests, frontend build, lint and browser smoke tests. The browser tests require Chrome and simulate authenticated state and degraded health at 390 and 1440 pixels. The backend tests exercise authentication helpers, file validation, metadata detection, simulated model outputs and decision rules. They do not measure real-world detection accuracy.

## Legacy desktop app

[legacy/main2.py](legacy/main2.py) preserves the standalone Tkinter and Keras version separately. Both webcam and file inputs use its five classifiers. Run it from a directory containing the original model_train folder using a separate TensorFlow and OpenCV environment. The web app uses PyTorch and does not import this script.
