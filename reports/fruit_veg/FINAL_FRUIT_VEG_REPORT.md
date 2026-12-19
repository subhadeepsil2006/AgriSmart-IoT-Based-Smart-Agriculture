# SmartAgri — Fruit & Vegetable Detection Module Report (Healthy vs Rotten)

**Date:** 2026-12-14  
**Source Dataset:** [Kaggle — Fruit and Vegetable Disease (Healthy vs Rotten)](https://www.kaggle.com/dsv/8463025) (`muhammad0subhan/fruit-and-vegetable-disease-healthy-vs-rotten`, version `1`, `2024-05-20`)  
**License:** **CC0: Public Domain**  
**Model Type:** Separate transfer-learned ImageNet MobileNetV2 (`224x224` RGB, `[-1, 1]` preprocessing) + BN/Dropout/256-D MLP head + `cos1280` OOD prototype gate (`ai-service/models/produce_ood_savedmodel`)

---

## 1. Automated Dataset Audit & Leakage-Safe Splits

Audited with [`ai-service/training/audit_fruit_veg_raw.py`](../../ai-service/training/audit_fruit_veg_raw.py) and split with [`ai-service/training/create_fruit_veg_splits.py`](../../ai-service/training/create_fruit_veg_splits.py):

- **Raw files downloaded & extracted:** `29,291` images across **`28` class folders** and **`14` produce categories** (`Apple`, `Banana`, `Bell Pepper`, `Carrot`, `Cucumber`, `Grape`, `Guava`, `Jujube`, `Mango`, `Orange`, `Pomegranate`, `Potato`, `Strawberry`, `Tomato` — note `Jujube` is present in the 28-folder dataset alongside all 13 prompt-listed categories).
- **Corruption check:** `0` corrupted images (`29,291 / 29,291` PIL-verified; `17,046` JPEG, `12,227` PNG, `17` WEBP, `1` MPO).
- **Duplicate & label-conflict cleanup:** Removed `5` rows involved in `2` cross-class SHA-256 label conflicts and `1,773` exact SHA-256 redundant copies.
- **Clean unique dataset (`27,513` images):** Grouped by perceptual 64-bit dHash similarity (Hamming distance `<= 4`) + normalized filename stems into leakage-safe **80 / 10 / 10** splits:
  - `train`: **`21,619`**
  - `validation`: **`2,784`**
  - `test`: **`3,110`**
  - Cross-split leakage (`dup_group_id`, within-class `dhash`, `sha256`): **`0`** across all checks ([`split_report.json`](split_report.json)).

---

## 2. Transfer-Learning Training & Independent Test Evaluation

Trained on CPU (`ai-service/training/train_produce_model.py`, cached `mobilenet_v2_weights_tf_dim_ordering_tf_kernels_1.0_224_no_top.h5`) with balanced clipped class weights, `label_smoothing=0.05`, Adam (`lr=1e-3`), `ReduceLROnPlateau`, and `EarlyStopping` (45 epochs, best weights restored from epoch 44; curves in [`training_curves.png`](training_curves.png)):

| Metric | Validation (`2,784`) | Independent Test (`3,110`) |
|---|---:|---:|
| **28-Class Accuracy** | **`97.49%`** | **`97.40%`** |
| **Macro F1-Score** | **`95.93%`** | **`95.76%`** |
| **Weighted F1-Score** | — | **`97.40%`** |
| **Macro Precision / Recall** | — | `95.43%` / `96.15%` |
| **14-Produce Category Accuracy** | — | **`98.52%`** |
| **Healthy vs Rotten Binary Accuracy** | — | **`98.65%`** |

- Export parity between Keras head and `produce_ood_savedmodel`: `max |p_head - p_sm| = 5.96e-07`.
- Per-class test report CSV & confusion matrix: [`classification_report_test.csv`](classification_report_test.csv), [`confusion_matrix_test.png`](confusion_matrix_test.png), [`test_evaluation.json`](test_evaluation.json).

---

## 3. OOD Rejection, White-Background Quality Calibration & End-to-End Verification

- **OOD (`cos1280` against `28` train centroids vs `118` PlantVillage leaves + UI screenshots/assets):** `AUROC = 0.9918` ([`calibration_report.json`](calibration_report.json)).
- **Calibrated thresholds (`ai-service/models/produce_thresholds.json`):**
  - `produce_min = 0.70`, `conf_min = 0.60`, `margin_min = 0.15`, `ood_cos_min = 0.54`
  - Image quality: `blur_laplacian_var_min = 4.0`, `dark_mean_max = 6.0`, `bright_saturated_frac_max = 0.92` (raised for produce studio photos on clean white backgrounds; passes **`2,783 / 2,784` (`99.96%`)** validation and **`3,110 / 3,110` (`100.0%`)** test images).
- **Full `3,110`-image test split with active thresholds:** Accepted `ok = 2,913 / 3,110` (`93.67%` coverage) with **`99.45%` exact accuracy**, holding back `36` `produce_only` and `161` `uncertain`.
- **Automated Verification (`after final edits`):**
  - `pytest -v test_plant_disease_api.py test_produce_api.py`: **`12 / 12 PASSED`** (`30.81s` — both Leaf and Produce modules green).
  - `84`-image 14-produce E2E check (`3` per class): `72/84` accepted (`ok`), `0` falsely rejected by quality filters, **`71 / 72` (`98.61%`)** accepted accuracy; **`40 / 41` (`97.56%`)** PlantVillage leaf & UI asset OOD probes safely blocked.
  - Live 3-tier full-stack smoke test (`:8000` FastAPI + `:5000` Node/Express proxy + `:4173` React preview): Passed for both `/api/predict/plant-disease` and `/api/predict/produce` (confirmed `Orange__Rotten` at `96.71%`, blocked PlantVillage leaf sent to produce detector as `uncertain`, and handled smartphone capture `media_1797258772021_d51c3306.jpg` cautiously as `uncertain` instead of mislabeling it as Tomato disease).

---

## 4. Known Scope & Limitations

1. **General Condition Only (No Invented Disease Names):** The dataset provides binary **Healthy vs. Rotten** labels per produce item. Outputs indicate visible surface condition and post-harvest handling guidance — never fabricated biological pathogen diagnoses.
2. **Real Smartphone Domain Shift:** On [`media_1797258772021_d51c3306.jpg`](file:///C:/Users/susru/.gemini/antigravity/brain/58f22dad-b39e-4028-a7f2-65e16308b808/.user_uploaded/media_1797258772021_d51c3306.jpg) (hand-held green-orange mandarin on a striped sheet in front of a laptop), the produce model stayed safely cautious (`status="uncertain"`, `low_produce_confidence`) rather than guessing (`best_guess_crop`), showing that cluttered indoor scenes and unripe/greenish citrus still benefit from clean single-fruit close-ups and live field-phone fine-tuning.
3. **Production Readiness:** Live outdoor field-camera testing on a physical phone + Render model redeploy remain required before production sign-off.
