/**
 * useCropAnalysis.ts
 * TanStack Query hooks for uploading a crop image, getting multi-crop AI analysis,
 * fetching Recent Scans history, and re-analyzing historical scans.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import api from '@/api/axios';
import { normalizeImageForInference } from '@/services/cameraService';
import {
  DEFAULT_DISCLAIMER,
  DEFAULT_HEALTHY_MESSAGE,
  PRODUCE_DISCLAIMER,
  PRODUCE_HEALTHY_MESSAGE,
  getDiseaseInfoEntry,
  getProduceInfoEntry,
  predictPlantDisease,
  predictProduce,
  type CropVerification,
  type DetectionMode,
  type DiagnosticSummary,
  type DiseaseInfoEntry,
  type ProduceInfoEntry,
  type PredictionCandidate,
  type PredictionResult,
  type PredictionStatus,
  type QualityMetrics,
} from '@/services/plantDiseaseApi';

export interface CropAnalysisDetails {
  detectionMode?: DetectionMode;
  status?: PredictionStatus;
  reasonCode?: string | null;
  predictedClass?: string | null;
  crop?: string | null;
  cropConfidence?: number;
  condition?: string | null;
  disease: string;
  confidence: number;
  severity: 'Low' | 'Moderate' | 'High' | 'None';
  recommendation: string;
  isHealthy?: boolean;
  topPredictions?: PredictionCandidate[];
  info?: DiseaseInfoEntry | null;
  produceInfo?: ProduceInfoEntry | null;
  limitation?: string | null;
  disclaimer?: string | null;
  quality?: QualityMetrics;
  diagnostics?: DiagnosticSummary;
  cropVerification?: CropVerification;
  analyzedAt?: string;
}

export interface AnalysisResult extends CropAnalysisDetails {
  imageId: string;
  imageUrl: string;
  capturedAt: string;
  modelConfigured: boolean;
}

export interface CropHistoryRecord {
  imageId: string;
  imageUrl: string;
  capturedAt: string;
  analysis: CropAnalysisDetails | null;
}

const SCAN_CACHE_KEY = 'agrismart_crop_scan_cache_v2';

function readScanCache(): Record<string, CropAnalysisDetails> {
  try {
    const raw = localStorage.getItem(SCAN_CACHE_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function writeScanCache(imageId: string, analysis: CropAnalysisDetails): void {
  try {
    const cache = readScanCache();
    cache[imageId] = analysis;
    localStorage.setItem(SCAN_CACHE_KEY, JSON.stringify(cache));
  } catch {
    // Ignore storage quota errors
  }
}

export function mapPredictionToAnalysis(aiResult: PredictionResult): CropAnalysisDetails {
  const mode: DetectionMode = aiResult.detection_mode === 'produce' ? 'produce' : 'leaf';
  const status: PredictionStatus = aiResult.status ?? 'ok';
  const analyzedAt = new Date().toISOString();
  const defaultDisclaimer = mode === 'produce' ? PRODUCE_DISCLAIMER : DEFAULT_DISCLAIMER;

  if (status === 'rejected' || status === 'uncertain') {
    return {
      detectionMode: mode,
      status,
      reasonCode: aiResult.reason_code ?? null,
      predictedClass: null,
      crop: null,
      cropConfidence: aiResult.produce_confidence ?? aiResult.crop_confidence,
      condition: 'Unknown',
      disease: 'Unknown',
      confidence: aiResult.confidence ?? 0,
      severity: 'None',
      recommendation:
        aiResult.message ||
        (mode === 'produce'
          ? 'Unable to identify this fruit or vegetable reliably. Please upload a clearer image.'
          : 'Unable to identify this plant reliably. Please upload a clearer image.'),
      isHealthy: false,
      topPredictions: [],
      info: null,
      produceInfo: null,
      limitation: aiResult.limitation ?? null,
      disclaimer: aiResult.disclaimer ?? defaultDisclaimer,
      quality: aiResult.quality,
      diagnostics: aiResult.diagnostics,
      cropVerification: aiResult.crop_verification,
      analyzedAt,
    };
  }

  if (status === 'crop_only' || status === 'produce_only') {
    const identifiedName = aiResult.produce ?? aiResult.crop ?? null;
    return {
      detectionMode: mode,
      status,
      reasonCode: aiResult.reason_code ?? (mode === 'produce' ? 'low_condition_confidence' : 'low_disease_confidence'),
      predictedClass: null,
      crop: identifiedName,
      cropConfidence: aiResult.produce_confidence ?? aiResult.crop_confidence,
      condition: 'Uncertain',
      disease: 'Uncertain',
      confidence: aiResult.confidence ?? 0,
      severity: 'None',
      recommendation:
        aiResult.message ||
        (mode === 'produce'
          ? 'Produce was identified, but Fresh/Healthy vs. Rotten condition is uncertain.'
          : 'The crop was identified, but the disease could not be determined reliably.'),
      isHealthy: false,
      topPredictions: aiResult.candidates ?? aiResult.top_3 ?? [],
      info: null,
      produceInfo: null,
      limitation: aiResult.limitation ?? null,
      disclaimer: aiResult.disclaimer ?? defaultDisclaimer,
      quality: aiResult.quality,
      diagnostics: aiResult.diagnostics,
      cropVerification: aiResult.crop_verification,
      analyzedAt,
    };
  }

  if (mode === 'produce') {
    const isHealthy = aiResult.is_healthy;
    const confidence = aiResult.confidence;
    const produce = aiResult.produce ?? aiResult.crop ?? null;
    const condition = aiResult.condition || (isHealthy ? 'Healthy' : 'Rotten');
    const produceInfo = (aiResult.info as ProduceInfoEntry | undefined) ?? getProduceInfoEntry(aiResult.predicted_class);
    const severity: 'Low' | 'Moderate' | 'High' | 'None' = isHealthy
      ? 'None'
      : confidence >= 85
      ? 'High'
      : confidence >= 65
      ? 'Moderate'
      : 'Low';
    const recommendation = isHealthy
      ? produceInfo?.advice || aiResult.message || PRODUCE_HEALTHY_MESSAGE
      : produceInfo?.advice || aiResult.message || `Visible spoilage indicators detected on ${produce || 'produce'}.`;

    return {
      detectionMode: 'produce',
      status: 'ok',
      reasonCode: null,
      predictedClass: aiResult.predicted_class,
      crop: produce,
      cropConfidence: aiResult.produce_confidence ?? aiResult.crop_confidence,
      condition,
      disease: condition,
      confidence,
      severity,
      recommendation,
      isHealthy,
      topPredictions: aiResult.top_3 ?? [],
      info: null,
      produceInfo,
      limitation: aiResult.limitation ?? produceInfo?.limitation ?? null,
      disclaimer: aiResult.disclaimer ?? PRODUCE_DISCLAIMER,
      quality: aiResult.quality,
      diagnostics: aiResult.diagnostics,
      cropVerification: aiResult.crop_verification,
      analyzedAt,
    };
  }

  const isHealthy = aiResult.is_healthy;
  const confidence = aiResult.confidence;
  const crop = aiResult.crop;
  const disease = isHealthy ? 'Healthy' : aiResult.disease || 'Unknown';
  const info = (aiResult.info as DiseaseInfoEntry | undefined) ?? getDiseaseInfoEntry(aiResult.predicted_class);

  let severity: 'Low' | 'Moderate' | 'High' | 'None' = 'None';
  let recommendation = '';

  if (isHealthy) {
    severity = 'None';
    recommendation = info?.advice || aiResult.message || DEFAULT_HEALTHY_MESSAGE;
  } else {
    severity = confidence >= 85 ? 'High' : confidence >= 65 ? 'Moderate' : 'Low';
    recommendation =
      info?.advice ||
      `${disease} detected${crop ? ` on ${crop}` : ''}. Inspect affected leaves and consult local agricultural advice.`;
  }

  return {
    detectionMode: 'leaf',
    status: 'ok',
    reasonCode: null,
    predictedClass: aiResult.predicted_class,
    crop,
    cropConfidence: aiResult.crop_confidence,
    disease,
    confidence,
    severity,
    recommendation,
    isHealthy,
    topPredictions: aiResult.top_3 ?? [],
    info,
    produceInfo: null,
    limitation: aiResult.limitation ?? info?.limitation ?? null,
    disclaimer: aiResult.disclaimer ?? DEFAULT_DISCLAIMER,
    quality: aiResult.quality,
    diagnostics: aiResult.diagnostics,
    cropVerification: aiResult.crop_verification,
    analyzedAt,
  };
}

export const useCropUpload = () => {
  const queryClient = useQueryClient();

  return useMutation<
    AnalysisResult,
    Error,
    { imageBase64: string; capturedAt: string; expectedCrop?: string; mode?: DetectionMode }
  >({
    mutationFn: async ({ imageBase64, capturedAt, expectedCrop, mode = 'leaf' }) => {
      const normalized = await normalizeImageForInference(imageBase64, 1024, 0.86);

      const aiResult = mode === 'produce'
        ? await predictProduce(normalized.blob, 'produce.jpg', expectedCrop)
        : await predictPlantDisease(normalized.blob, 'crop.jpg', expectedCrop);
      const analysisDetails = mapPredictionToAnalysis(aiResult);

      let savedImageId = 'local-' + Date.now();
      let savedImageUrl = normalized.dataUrl;

      // Save to backend history when the image passes quality check and reaches a category decision
      if (
        analysisDetails.status === 'ok' ||
        analysisDetails.status === 'crop_only' ||
        analysisDetails.status === 'produce_only'
      ) {
        try {
          const saveRes = await api.post('/crop/upload', {
            imageBase64: normalized.dataUrl,
            capturedAt,
            expectedCrop,
            detectionMode: mode,
            analysis: {
              detectionMode: mode,
              status: analysisDetails.status,
              reasonCode: analysisDetails.reasonCode ?? undefined,
              predictedClass: analysisDetails.predictedClass ?? undefined,
              crop: analysisDetails.crop ?? undefined,
              cropConfidence: analysisDetails.cropConfidence,
              condition: analysisDetails.condition ?? undefined,
              disease: analysisDetails.disease,
              confidence: analysisDetails.confidence,
              severity: analysisDetails.severity,
              recommendation: analysisDetails.recommendation,
              limitation: analysisDetails.limitation ?? undefined,
              isHealthy: analysisDetails.isHealthy,
              topPredictions: analysisDetails.topPredictions,
            },
          });
          if (saveRes.data?.imageId) {
            savedImageId = saveRes.data.imageId;
            writeScanCache(savedImageId, analysisDetails);
          }
          if (saveRes.data?.imageUrl) {
            savedImageUrl = saveRes.data.imageUrl;
          }
          await queryClient.invalidateQueries({ queryKey: ['cropHistory'] });
        } catch (err: any) {
          console.error('[CropHealth] Image/analysis save FAILED:', err?.message);
        }
      }

      return {
        imageId: savedImageId,
        imageUrl: savedImageUrl,
        capturedAt,
        ...analysisDetails,
        modelConfigured: true,
      };
    },
  });
};

export const useReanalyzeCrop = () => {
  const queryClient = useQueryClient();

  return useMutation<
    CropAnalysisDetails,
    Error,
    { imageId: string; imageUrl: string; expectedCrop?: string; mode?: DetectionMode }
  >({
    mutationFn: async ({ imageId, imageUrl, expectedCrop, mode = 'leaf' }) => {
      const response = await fetch(imageUrl);
      if (!response.ok) {
        throw new Error('Could not load saved crop image for re-analysis.');
      }
      const rawBlob = await response.blob();
      const { blob } = await normalizeImageForInference(rawBlob, 1024, 0.86);
      const aiResult = mode === 'produce'
        ? await predictProduce(blob, 'produce.jpg', expectedCrop)
        : await predictPlantDisease(blob, 'crop.jpg', expectedCrop);
      const analysisDetails = mapPredictionToAnalysis(aiResult);

      writeScanCache(imageId, analysisDetails);

      try {
        await api.patch(`/crop/history/${imageId}`, {
          detectionMode: mode,
          status: analysisDetails.status,
          reasonCode: analysisDetails.reasonCode ?? undefined,
          predictedClass: analysisDetails.predictedClass ?? undefined,
          crop: analysisDetails.crop ?? undefined,
          cropConfidence: analysisDetails.cropConfidence,
          condition: analysisDetails.condition ?? undefined,
          disease: analysisDetails.disease,
          confidence: analysisDetails.confidence,
          severity: analysisDetails.severity,
          recommendation: analysisDetails.recommendation,
          limitation: analysisDetails.limitation ?? undefined,
          isHealthy: analysisDetails.isHealthy,
          topPredictions: analysisDetails.topPredictions,
        });
      } catch (err: any) {
        console.warn('[CropHealth] Backend history update skipped/failed:', err?.message);
      }

      queryClient.setQueryData<{ count: number; records: CropHistoryRecord[] }>(
        ['cropHistory'],
        (old) => {
          if (!old) return old;
          return {
            ...old,
            records: old.records.map((rec) =>
              rec.imageId === imageId ? { ...rec, analysis: analysisDetails } : rec
            ),
          };
        }
      );

      return analysisDetails;
    },
  });
};

export const useCropHistory = () => {
  return useQuery<{ count: number; records: CropHistoryRecord[] }>({
    queryKey: ['cropHistory'],
    queryFn: async () => {
      const response = await api.get('/crop/history', { params: { limit: 50 } });
      const data = response.data as { count: number; records: CropHistoryRecord[] };
      const cache = readScanCache();

      return {
        ...data,
        records: data.records.map((rec) => {
          const cached = cache[rec.imageId];
          if (cached && (!rec.analysis || rec.analysis.disease === 'Unknown')) {
            return { ...rec, analysis: cached };
          }
          if (rec.analysis && !rec.analysis.info && !rec.analysis.produceInfo && rec.analysis.predictedClass) {
            const isProduce =
              rec.analysis.detectionMode === 'produce' || rec.analysis.predictedClass.includes('__') && !rec.analysis.predictedClass.includes('___');
            return {
              ...rec,
              analysis: {
                ...rec.analysis,
                detectionMode: isProduce ? 'produce' : 'leaf',
                ...(isProduce
                  ? { produceInfo: getProduceInfoEntry(rec.analysis.predictedClass) }
                  : { info: getDiseaseInfoEntry(rec.analysis.predictedClass) }),
              },
            };
          }
          return rec;
        }),
      };
    },
    staleTime: 30000,
  });
};
