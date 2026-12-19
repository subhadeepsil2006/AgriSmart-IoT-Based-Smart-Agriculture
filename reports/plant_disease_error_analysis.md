# Plant Disease Error Analysis

## 10 Most Confused Class Pairs
| True Class | Predicted Class | Count |
|------------|-----------------|-------|
| Grape___Black_rot | Grape___Esca_(Black_Measles) | 109 |
| Orange___Haunglongbing_(Citrus_greening) | Soybean___healthy | 101 |
| Tomato___Tomato_Yellow_Leaf_Curl_Virus | Tomato___Tomato_mosaic_virus | 93 |
| Strawberry___Leaf_scorch | Potato___Early_blight | 88 |
| Apple___healthy | Soybean___healthy | 77 |
| Tomato___Target_Spot | Tomato___healthy | 73 |
| Tomato___Spider_mites Two-spotted_spider_mite | Tomato___healthy | 61 |
| Tomato___Late_blight | Tomato___Tomato_mosaic_virus | 58 |
| Tomato___Septoria_leaf_spot | Tomato___Tomato_Yellow_Leaf_Curl_Virus | 58 |
| Tomato___Septoria_leaf_spot | Tomato___Tomato_mosaic_virus | 55 |

## Classes with Lowest Recall
| Class | Recall | F1 | Support |
|-------|--------|----|---------|
| Apple___Apple_scab | 0.0000 | 0.0000 | 57.0 |
| Apple___Black_rot | 0.0000 | 0.0000 | 66.0 |
| Apple___Cedar_apple_rust | 0.0000 | 0.0000 | 28.0 |
| Peach___healthy | 0.0000 | 0.0000 | 39.0 |
| Potato___Late_blight | 0.0000 | 0.0000 | 100.0 |

## Classes with Lowest F1
| Class | Recall | F1 | Support |
|-------|--------|----|---------|
| Apple___Apple_scab | 0.0000 | 0.0000 | 57.0 |
| Apple___Black_rot | 0.0000 | 0.0000 | 66.0 |
| Apple___Cedar_apple_rust | 0.0000 | 0.0000 | 28.0 |
| Peach___healthy | 0.0000 | 0.0000 | 39.0 |
| Potato___Late_blight | 0.0000 | 0.0000 | 100.0 |

## Confusion Visual Similarity Note
Review the confused pairs above. High confusion often occurs between different diseases on the same crop, or between early blight and late blight stages.
