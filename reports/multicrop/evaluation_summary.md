# Multi-Crop MobileNetV2 Evaluation Summary (Phase 3 SavedModel)

## Test Split Metrics (5,478 leakage-safe images, 38 classes, 14 crops)
- **Test Accuracy:** 93.23%
- **Macro F1-Score:** 91.18%
- **Weighted F1-Score:** 93.31%
- **Macro Precision:** 90.44%
- **Macro Recall:** 92.78%
- **14-Crop Identification Accuracy:** 98.47%

## Validation Split Metrics (5,474 images)
- **Validation Accuracy:** 92.80%
- **Validation Macro F1:** 91.15%
- **14-Crop Identification Accuracy:** 98.39%

## Calibrated Inference Thresholds
- `crop_min`: 0.75, `conf_min`: 0.65, `margin_min`: 0.15
- Quality gates: `blur_laplacian_var_min=20.0`, `dark_mean_max=20.0`, `bright_saturated_frac_max=0.45`

## Per-Class Test Performance
| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Apple___Apple_scab | 0.9474 | 0.9474 | 0.9474 | 57 |
| Apple___Black_rot | 0.9000 | 0.9545 | 0.9265 | 66 |
| Apple___Cedar_apple_rust | 0.9032 | 1.0000 | 0.9492 | 28 |
| Apple___healthy | 0.9747 | 0.9448 | 0.9595 | 163 |
| Blueberry___healthy | 0.9937 | 0.9812 | 0.9874 | 160 |
| Cherry_(including_sour)___Powdery_mildew | 0.9794 | 0.9694 | 0.9744 | 98 |
| Cherry_(including_sour)___healthy | 0.9540 | 1.0000 | 0.9765 | 83 |
| Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot | 0.8043 | 0.7255 | 0.7629 | 51 |
| Corn_(maize)___Common_rust_ | 1.0000 | 0.9748 | 0.9872 | 119 |
| Corn_(maize)___Northern_Leaf_Blight | 0.8411 | 0.9184 | 0.8780 | 98 |
| Corn_(maize)___healthy | 1.0000 | 1.0000 | 1.0000 | 116 |
| Grape___Black_rot | 0.9500 | 0.9500 | 0.9500 | 120 |
| Grape___Esca_(Black_Measles) | 0.9437 | 0.9571 | 0.9504 | 140 |
| Grape___Leaf_blight_(Isariopsis_Leaf_Spot) | 1.0000 | 0.9630 | 0.9811 | 108 |
| Grape___healthy | 1.0000 | 1.0000 | 1.0000 | 42 |
| Orange___Haunglongbing_(Citrus_greening) | 0.9979 | 0.9959 | 0.9969 | 484 |
| Peach___Bacterial_spot | 0.9953 | 0.9214 | 0.9569 | 229 |
| Peach___healthy | 0.7358 | 1.0000 | 0.8478 | 39 |
| Pepper,_bell___Bacterial_spot | 0.9167 | 0.9649 | 0.9402 | 114 |
| Pepper,_bell___healthy | 0.9162 | 0.9808 | 0.9474 | 156 |
| Potato___Early_blight | 0.9394 | 0.9300 | 0.9347 | 100 |
| Potato___Late_blight | 0.8679 | 0.9200 | 0.8932 | 100 |
| Potato___healthy | 0.5652 | 0.8125 | 0.6667 | 16 |
| Raspberry___healthy | 1.0000 | 0.9773 | 0.9885 | 44 |
| Soybean___healthy | 0.9870 | 0.9690 | 0.9779 | 548 |
| Squash___Powdery_mildew | 1.0000 | 1.0000 | 1.0000 | 184 |
| Strawberry___Leaf_scorch | 1.0000 | 0.9843 | 0.9921 | 127 |
| Strawberry___healthy | 1.0000 | 1.0000 | 1.0000 | 48 |
| Tomato___Bacterial_spot | 0.9249 | 0.9292 | 0.9271 | 212 |
| Tomato___Early_blight | 0.6471 | 0.6667 | 0.6567 | 99 |
| Tomato___Late_blight | 0.9427 | 0.7872 | 0.8580 | 188 |
| Tomato___Leaf_Mold | 0.7132 | 0.9583 | 0.8178 | 96 |
| Tomato___Septoria_leaf_spot | 0.9158 | 0.8657 | 0.8900 | 201 |
| Tomato___Spider_mites Two-spotted_spider_mite | 0.7130 | 0.9464 | 0.8133 | 168 |
| Tomato___Target_Spot | 0.7917 | 0.6786 | 0.7308 | 140 |
| Tomato___Tomato_Yellow_Leaf_Curl_Virus | 0.9941 | 0.9479 | 0.9704 | 537 |
| Tomato___Tomato_mosaic_virus | 0.6271 | 1.0000 | 0.7708 | 37 |
| Tomato___healthy | 0.9835 | 0.7346 | 0.8410 | 162 |
