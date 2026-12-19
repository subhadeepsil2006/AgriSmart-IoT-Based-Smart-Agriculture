import axios from 'axios';
import diseaseInfoData from '@/data/diseaseInfo.json';
import produceInfoData from '@/data/produceInfo.json';

export type DetectionMode = 'leaf' | 'produce';

const aiBaseURL =
  import.meta.env.VITE_AI_SERVICE_URL ||
  (import.meta.env.PROD ? '' : 'http://localhost:8000');

if (import.meta.env.PROD && !import.meta.env.VITE_AI_SERVICE_URL) {
  console.error(
    '[AgriSmart] CRITICAL: VITE_AI_SERVICE_URL is not set in the production build. ' +
    'AI predictions will fail. Set this variable in frontend/.env.production before building the APK.'
  );
}

const aiApi = axios.create({
  baseURL: aiBaseURL,
});

export interface DiseaseInfoEntry {
  class_name: string;
  crop_key: string;
  crop: string;
  disease: string;
  is_healthy: boolean;
  summary: string;
  symptoms: string[];
  causes: string[];
  prevention: string[];
  treatment: string[];
  advice: string;
  limitation?: string | null;
}

export interface ProduceInfoEntry {
  class_name: string;
  produce_key: string;
  produce: string;
  condition: 'Healthy' | 'Rotten';
  is_healthy: boolean;
  summary: string;
  visible_indicators: string[];
  handling_guidance: string[];
  advice: string;
  limitation?: string | null;
}

export interface CropSummaryMeta {
  key: string;
  display: string;
  limitation: string | null;
}

export const SUPPORTED_CROPS: CropSummaryMeta[] = Object.entries(diseaseInfoData.crops).map(
  ([key, meta]) => ({
    key,
    display: meta.display,
    limitation: meta.limitation ?? null,
  })
);

export const PRODUCE_CATEGORIES: CropSummaryMeta[] = Object.entries(produceInfoData.produces).map(
  ([key, meta]) => ({
    key,
    display: meta.display,
    limitation: meta.limitation ?? null,
  })
);

export const DEFAULT_DISCLAIMER: string = diseaseInfoData.disclaimer;
export const DEFAULT_HEALTHY_MESSAGE: string = diseaseInfoData.healthy_message;
export const PRODUCE_DISCLAIMER: string = produceInfoData.disclaimer;
export const PRODUCE_HEALTHY_MESSAGE: string = produceInfoData.healthy_message;

export function getDiseaseInfoEntry(className?: string | null): DiseaseInfoEntry | null {
  if (!className) return null;
  const map = diseaseInfoData.classes as Record<string, DiseaseInfoEntry>;
  return map[className] ?? null;
}

export function getProduceInfoEntry(className?: string | null): ProduceInfoEntry | null {
  if (!className) return null;
  const map = produceInfoData.classes as Record<string, ProduceInfoEntry>;
  return map[className] ?? null;
}

export interface PredictionCandidate {
  predicted_class: string;
  crop_key?: string;
  produce_key?: string;
  confidence: number;
  crop: string;
  produce?: string;
  disease: string;
  condition?: string;
  is_healthy: boolean;
}

export interface QualityMetrics {
  format?: string;
  width?: number;
  height?: number;
  laplacian_variance?: number;
  mean_luminance?: number;
  saturated_fraction?: number;
  green_fraction?: number;
  warnings?: string[];
}

export interface DiagnosticSummary {
  cause: string;
  cause_label: string;
  explanation: string;
  next_step?: string;
  quality_ok?: boolean;
  ood_passed?: boolean;
  ood_similarity?: number;
  ood_threshold?: number;
  category_confidence?: number;
  category_threshold?: number;
  condition_confidence?: number;
  condition_threshold?: number;
}

export interface CropVerification {
  expected_crop: string;
  expected_crop_key?: string;
  expected_crop_confidence?: number;
  supported: boolean;
  matches_prediction: boolean;
  note?: string;
}

export type PredictionStatus = 'ok' | 'crop_only' | 'produce_only' | 'uncertain' | 'rejected';

export interface PredictionResult {
  detection_mode?: DetectionMode;
  status?: PredictionStatus;
  reason_code?: string | null;
  message?: string | null;
  predicted_class: string | null;
  confidence: number;
  crop: string | null;
  crop_key?: string | null;
  crop_confidence?: number;
  produce?: string | null;
  produce_key?: string | null;
  produce_confidence?: number;
  condition?: string | null;
  disease: string | null;
  is_healthy: boolean;
  top_3: PredictionCandidate[];
  candidates?: PredictionCandidate[];
  info?: DiseaseInfoEntry | ProduceInfoEntry;
  limitation?: string | null;
  disclaimer?: string | null;
  quality?: QualityMetrics;
  diagnostics?: DiagnosticSummary;
  crop_verification?: CropVerification;
  best_guess_crop?: string;
  best_guess_confidence?: number;
}

const AI_PREDICTION_TIMEOUT_MS = 120_000;

async function postImagePrediction(endpoint: string, formData: FormData, logTag: string): Promise<PredictionResult> {
  const startTime = Date.now();
  try {
    const response = await aiApi.post<PredictionResult>(endpoint, formData, {
      timeout: AI_PREDICTION_TIMEOUT_MS,
    });
    const duration = ((Date.now() - startTime) / 1000).toFixed(1);
    console.log(`[${logTag}] Response received in ${duration}s`, response.data);
    return response.data;
  } catch (error: any) {
    if (error.response) {
      const status = error.response.status;
      const detail = error.response.data?.detail || error.response.data?.message || 'Unknown error occurred.';
      if (status === 400) {
        throw new Error(`Invalid image: ${detail}`);
      } else if (status === 413) {
        throw new Error('Image file is too large. Maximum size is 12 MB.');
      } else if (status === 422) {
        throw new Error('Validation error: Please ensure you uploaded a valid image.');
      } else if (status === 503) {
        throw new Error('AI prediction service is currently unavailable. Please try again later.');
      } else {
        throw new Error(`Server error (${status}): ${detail}`);
      }
    } else if (error.code === 'ECONNABORTED' || error.message?.includes('timeout')) {
      throw new Error(
        'AI prediction timed out while the model was waking up. Please tap Retry in a moment.'
      );
    } else if (error.request) {
      throw new Error('Network error: Unable to reach the AI service. Please check your connection.');
    } else {
      throw new Error(`Error: ${error.message}`);
    }
  }
}

/**
 * Sends an image file directly to the AI service for 14-crop plant leaf disease prediction.
 */
export const predictPlantDisease = async (
  image: File | Blob,
  filename: string = 'image.jpg',
  expectedCrop?: string
): Promise<PredictionResult> => {
  const formData = new FormData();
  formData.append('file', image, filename);
  if (expectedCrop && expectedCrop !== 'auto') {
    formData.append('expected_crop', expectedCrop);
  }
  return postImagePrediction('/predict/plant-disease', formData, 'PlantDisease');
};

/**
 * Sends an image file to the dedicated Fruit & Vegetable Healthy vs Rotten detector.
 */
export const predictProduce = async (
  image: File | Blob,
  filename: string = 'image.jpg',
  expectedProduce?: string
): Promise<PredictionResult> => {
  const formData = new FormData();
  formData.append('file', image, filename);
  if (expectedProduce && expectedProduce !== 'auto') {
    formData.append('expected_produce', expectedProduce);
  }
  return postImagePrediction('/predict/produce', formData, 'ProduceAI');
};
