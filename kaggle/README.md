# Phase 1: FASHN VTON v1.5 model server on Kaggle

## What's here
- `tryon_phase1_kaggle.ipynb`: upload to Kaggle. Loads FASHN VTON v1.5 on the free GPU, starts an API and opens a public link.

## What each try-on does
1. **Clothing photo is auto-cropped.** White or transparent borders are trimmed, so the garment fills the frame.
2. **FASHN generates 1–4 versions.** Pick the best fit.
3. **Upscale 2×** with Real-ESRGAN, so 576×768 becomes 1152×1536.
4. **Your real face is restored.** Your original face is blended back in, and this is skipped automatically if it doesn't line up.
5. **Colour fix.** The garment is shifted to the product photo's colours. A version without the fix is kept, so you can flip between them.

If any of steps 3–5 fails, that step is skipped and a note appears under the status line. The try-on itself still works.

## Run it on Kaggle
1. In your current Kaggle notebook: **File → Import Notebook** → pick the new `tryon_phase1_kaggle.ipynb`.
2. Settings: Accelerator = **GPU T4 x2**, Internet = **On**.
3. **Run → Restart & clear cell outputs**, then **Run All**. Downloads you already have are kept.
4. At the end of cell 2, every line should say **OK**. "SKIP (optional)" is fine.
5. Cell 7 prints a **new link and key**.

## The test page
| Setting | What it does |
|---|---|
| Clothing type | `Top` (shirt, hoodie, Punjabi/kurta alone) · `Bottom` · `Full set / long` (salwar kameez, Punjabi + pajama, dress, sari) |
| Clothing photo shows | `Someone wearing it` or `Laid flat / on a hanger` |
| Versions | 1–4. Each extra version adds about the same time again |
| Colour fix | Matches the garment to the product photo's colours. Use the *Colour fix: on/off* button under each result to compare |
| Keep my real face | Puts your original face back |
| Upscale 2× | Sharper, bigger result |
| **Quality settings** | |
| Follow the garment | Normal 1.5 / Closer 2.0 / Closest 2.5. Higher copies the garment more strictly. Try 2.0 if details drift |
| Steps | 30 / 40 / 50. More is slightly better and slower |
| Seed | Empty = random each time. Type the seed shown after a good result to get it again |
| Masked mode | A different way of removing your old clothes. Try it if bits of your old outfit show through |

## Photos that give the best results
- **You:** bright even light (daylight is best), phone at chest height (not from below), standing straight, plain wall, body visible to the knees.
- **Clothing:** the whole garment visible, plain background, good light.

## If something breaks
After any error, use **Run → Restart & clear cell outputs**, then **Run All**.

| Problem | Fix |
|---|---|
| Cell 1: "No GPU" | Settings → Accelerator → GPU T4 x2, then restart the session |
| Cell 2: download fails | Internet is off. Settings → Internet → On |
| Cell 2: a line says FAIL | Send Claude a screenshot of that cell |
| Warnings about onnxruntime or CUDA providers | Harmless. Pose detection falls back to the CPU (slightly slower) |
| Note: "made versions one at a time" | The GPU ran short of memory for a batch, so it did them one by one. Results are fine, just slower |
| Note: "face restore skipped" | The face moved too much between photo and result. The result keeps the model's face |
| Link stopped working | The session ended. Run All again; you get a new URL and key |
| 401 error | Wrong key. Copy the latest one from cell 7 |

The URL and key change every session. Free Kaggle sessions stop after about 9–12 hours, or sooner if idle (cell 8 helps).

FASHN VTON v1.5 is Apache-2.0, and Real-ESRGAN is BSD-3: both are free to use commercially. FASHN's human-parser part has its own license, which we'll check before selling.
