import { Request, Response } from 'express';
import { v2 as cloudinary } from 'cloudinary';
import axios from 'axios';
import { v4 as uuidv4 } from 'uuid';
import { z } from 'zod';
import CropImage from '../models/CropImage';
import DiseaseAnalysis, { type ITopPrediction } from '../models/DiseaseAnalysis';
import { dispatchCropHealthNotification } from '../services/notificationDispatcher';

const clientAnalysisSchema = z.object({
  detectionMode: z.enum(['leaf', 'produce']).optional(),
  status: z.enum(['ok', 'crop_only', 'produce_only', 'uncertain', 'rejected']).optional(),
  reasonCode: z.string().optional(),
  predictedClass: z.string().optional(),
  crop: z.string().optional(),
  cropConfidence: z.number().min(0).max(100).optional(),
  condition: z.string().optional(),
  disease: z.string().min(1),
  confidence: z.number().min(0).max(100),
  severity: z.enum(['Low', 'Moderate', 'High', 'None']),
  recommendation: z.string().min(1),
  limitation: z.string().optional(),
  isHealthy: z.boolean().optional(),
  topPredictions: z.array(z.object({
    predicted_class: z.string(),
    confidence: z.number(),
    crop: z.string(),
    disease: z.string(),
    is_healthy: z.boolean(),
  })).optional(),
});

// Cloudinary is configured lazily inside the handler so that
// dotenv has already populated process.env by the time it runs.

// In production AI_SERVICE_URL must be set via environment variable.
// Development falls back to localhost:8000 ONLY when NODE_ENV !== 'production'.
// In production, a missing AI_SERVICE_URL causes requests to fail with a clear
// 503 — never silently connecting to localhost which the Render host cannot reach.
const _aiServiceUrl = process.env.AI_SERVICE_URL;
let AI_SERVICE_URL: string | null = _aiServiceUrl ||
  (process.env.NODE_ENV !== 'production' ? 'http://localhost:8000' : null);

if (AI_SERVICE_URL && (AI_SERVICE_URL.includes('ngrok') || AI_SERVICE_URL === 'https://smartagri-ai.onrender.com')) {
  console.log('[CropController] Overriding AI_SERVICE_URL with production URL');
  AI_SERVICE_URL = 'https://smartagri-ai-78su.onrender.com';
}

/**
 * POST /api/crop/upload
 * Accepts a base64-encoded image from the Android app,
 * uploads to Cloudinary, calls the AI service, saves results to MongoDB.
 * 
 * Body: { imageBase64: string (data URI or raw base64), capturedAt?: string }
 */
export const uploadAndAnalyzeCrop = async (req: Request, res: Response): Promise<void> => {
  try {
    const userId = (req as any).user?.id || (req as any).user?._id;
    let imageBase64 = req.body.imageBase64;
    const capturedAt = req.body.capturedAt;

    // Handle multipart/form-data via multer
    if (req.file) {
      const b64 = req.file.buffer.toString('base64');
      const mime = req.file.mimetype || 'image/jpeg';
      imageBase64 = `data:${mime};base64,${b64}`;
    }

    if (!imageBase64) {
      res.status(400).json({ message: 'Image data is required (either file or imageBase64)' });
      return;
    }

    // ── 1. Upload image to Cloudinary ─────────────────────────────────────────
    const dotenv = require('dotenv');
    dotenv.config({ override: true }); // Force reload .env file to pick up live changes without full server restart

    if (!process.env.CLOUDINARY_CLOUD_NAME || !process.env.CLOUDINARY_API_KEY || !process.env.CLOUDINARY_API_SECRET) {
      res.status(503).json({
        message: 'Image storage is not configured. Please add Cloudinary credentials to the server environment.',
      });
      return;
    }

    // Configure lazily — env vars are guaranteed loaded by this point
    cloudinary.config({
      cloud_name: process.env.CLOUDINARY_CLOUD_NAME,
      api_key: process.env.CLOUDINARY_API_KEY,
      api_secret: process.env.CLOUDINARY_API_SECRET,
    });

    const uploadResult = await cloudinary.uploader.upload(imageBase64, {
      folder: 'agrismart/crop-images',
      resource_type: 'image',
      transformation: [{ quality: 'auto', fetch_format: 'auto' }],
    });

    const imageId = uuidv4();

    // ── 2. Save CropImage record ───────────────────────────────────────────────
    await CropImage.create({
      imageId,
      ownerId: userId,
      imageUrl: uploadResult.secure_url,
      publicId: uploadResult.public_id,
      capturedAt: capturedAt ? new Date(capturedAt) : new Date(),
    });

    // ── 3. Use precomputed client prediction if provided, else call AI service ─
    const detectionMode: 'leaf' | 'produce' =
      req.body.detectionMode === 'produce' ? 'produce' : 'leaf';

    let aiResult: {
      detectionMode?: 'leaf' | 'produce' | undefined;
      status?: 'ok' | 'crop_only' | 'produce_only' | 'uncertain' | 'rejected' | undefined;
      reasonCode?: string | undefined;
      predictedClass?: string | undefined;
      crop?: string | undefined;
      cropConfidence?: number | undefined;
      condition?: string | undefined;
      disease: string;
      confidence: number;
      severity: 'Low' | 'Moderate' | 'High' | 'None';
      recommendation: string;
      limitation?: string | undefined;
      isHealthy?: boolean | undefined;
      topPredictions?: ITopPrediction[] | undefined;
      modelConfigured: boolean;
    };

    const parsedClientAnalysis = req.body.analysis
      ? clientAnalysisSchema.safeParse(req.body.analysis)
      : null;

    if (parsedClientAnalysis?.success && (parsedClientAnalysis.data.disease !== 'Unknown' || parsedClientAnalysis.data.status)) {
      aiResult = {
        detectionMode,
        ...parsedClientAnalysis.data,
        modelConfigured: true,
      };
      console.log(`[CropController] Using client AI prediction: mode=${aiResult.detectionMode || 'leaf'}, status=${aiResult.status || 'ok'}, crop=${aiResult.crop || 'N/A'}, disease=${aiResult.disease}, confidence=${aiResult.confidence}%`);
    } else if (!AI_SERVICE_URL) {
      console.error('[CropController] AI_SERVICE_URL environment variable is not set. Set it to the Render AI service URL.');
      aiResult = {
        detectionMode,
        status: 'uncertain',
        disease: 'Unknown',
        confidence: 0,
        severity: 'None',
        recommendation: 'AI service is not configured on this server. Contact the system administrator.',
        modelConfigured: false,
      };
    } else {
      try {
        const expectedCrop = typeof req.body.expectedCrop === 'string' ? req.body.expectedCrop : undefined;
        const aiEndpoint = detectionMode === 'produce' ? `${AI_SERVICE_URL}/predict/produce-url` : `${AI_SERVICE_URL}/predict`;
        const isLocalAi = /^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/i.test(AI_SERVICE_URL);
        const aiResponse = await axios.post(
          aiEndpoint,
          { imageUrl: uploadResult.secure_url, ...(expectedCrop ? { expectedCrop } : {}) },
          {
            timeout: 120000,  // 120s — covers Render cold-start + model load
            ...(isLocalAi ? { proxy: false as const } : {}),
          }
        );
        const d = aiResponse.data;
        aiResult = {
          detectionMode: d.detection_mode === 'produce' ? 'produce' : detectionMode,
          status: d.status,
          reasonCode: d.reason_code ?? undefined,
          predictedClass: d.predicted_class ?? undefined,
          crop: d.produce ?? d.crop ?? undefined,
          cropConfidence: typeof (d.produce_confidence ?? d.crop_confidence) === 'number'
            ? (d.produce_confidence ?? d.crop_confidence)
            : undefined,
          condition: d.condition ?? undefined,
          disease: d.disease ?? d.condition ?? 'Unknown',
          confidence: d.confidence,
          severity: d.severity,
          recommendation: d.recommendation,
          limitation: d.limitation ?? undefined,
          isHealthy: typeof d.is_healthy === 'boolean' ? d.is_healthy : undefined,
          topPredictions: Array.isArray(d.top_3) ? d.top_3 : undefined,
          modelConfigured: true,
        };
        console.log(`[CropController] AI prediction OK: mode=${aiResult.detectionMode}, status=${aiResult.status || 'ok'}, crop=${aiResult.crop || 'N/A'}, disease=${aiResult.disease}, confidence=${aiResult.confidence}%`);
      } catch (aiError: any) {
        // Categorize the failure — NEVER fabricate AI results
        const isTimeout = aiError.code === 'ECONNABORTED' || aiError.message?.includes('timeout');
        const isServiceDown = aiError.code === 'ECONNREFUSED' || aiError.code === 'ENOTFOUND' || aiError.code === 'ERR_NETWORK';
        const isModelNotConfigured =
          aiError.response?.status === 503 ||
          aiError.response?.data?.error === 'AI model is not configured';

        let recommendation: string;
        if (isTimeout) {
          recommendation = 'AI service timed out. The model may be loading — please try again in a moment.';
          console.error(`[CropController] AI timeout calling ${AI_SERVICE_URL}/predict:`, aiError.message);
        } else if (isServiceDown) {
          recommendation = 'AI service is unreachable. Please ensure the AI service is deployed and running.';
          console.error(`[CropController] AI service unreachable at ${AI_SERVICE_URL}:`, aiError.code);
        } else if (isModelNotConfigured) {
          recommendation = 'AI model failed to load on the AI service. Check the AI service logs.';
          console.error('[CropController] AI model not configured:', aiError.response?.data);
        } else {
          recommendation = 'AI analysis failed. Please try again later.';
          console.error('[CropController] Unexpected AI error:', aiError.message);
        }

        aiResult = {
          detectionMode,
          status: 'uncertain',
          disease: 'Unknown',
          confidence: 0,
          severity: 'None',
          recommendation,
          modelConfigured: false,
        };
      }
    }

    // ── 4. Save DiseaseAnalysis record ────────────────────────────────────────
    await DiseaseAnalysis.create({
      imageId,
      ownerId: userId,
      detectionMode: aiResult.detectionMode ?? detectionMode,
      ...(aiResult.status ? { status: aiResult.status } : {}),
      ...(aiResult.reasonCode ? { reasonCode: aiResult.reasonCode } : {}),
      ...(aiResult.predictedClass ? { predictedClass: aiResult.predictedClass } : {}),
      ...(aiResult.crop ? { crop: aiResult.crop } : {}),
      ...(typeof aiResult.cropConfidence === 'number' ? { cropConfidence: aiResult.cropConfidence } : {}),
      ...(aiResult.condition ? { condition: aiResult.condition } : {}),
      disease: aiResult.disease,
      confidence: aiResult.confidence,
      severity: aiResult.severity,
      recommendation: aiResult.recommendation,
      ...(aiResult.limitation ? { limitation: aiResult.limitation } : {}),
      ...(typeof aiResult.isHealthy === 'boolean' ? { isHealthy: aiResult.isHealthy } : {}),
      ...(aiResult.topPredictions ? { topPredictions: aiResult.topPredictions } : {}),
      analyzedAt: new Date(),
    });

    // ── 5. Dispatch crop health notification via FCM ──────────────────────────
    const isConfirmedDisease =
      aiResult.modelConfigured &&
      (!aiResult.status || aiResult.status === 'ok') &&
      aiResult.disease !== 'Healthy' &&
      aiResult.disease !== 'Unknown' &&
      aiResult.disease !== 'Uncertain' &&
      aiResult.severity !== 'None';

    if (isConfirmedDisease) {
      // Fire-and-forget — never blocks response to the Android app
      dispatchCropHealthNotification(userId, {
        disease: aiResult.disease,
        confidence: aiResult.confidence,
        severity: aiResult.severity,
        recommendation: aiResult.recommendation,
      }).catch((err) => {
        console.error('[CropController] Notification dispatch error:', err?.message);
      });
    }

    // ── 6. Return full result ─────────────────────────────────────────────────
    res.status(200).json({
      imageId,
      imageUrl: uploadResult.secure_url,
      capturedAt: new Date(),
      detectionMode: aiResult.detectionMode ?? detectionMode,
      ...(aiResult.status ? { status: aiResult.status } : {}),
      ...(aiResult.reasonCode ? { reasonCode: aiResult.reasonCode } : {}),
      ...(aiResult.predictedClass ? { predictedClass: aiResult.predictedClass } : {}),
      ...(aiResult.crop ? { crop: aiResult.crop } : {}),
      ...(typeof aiResult.cropConfidence === 'number' ? { cropConfidence: aiResult.cropConfidence } : {}),
      ...(aiResult.condition ? { condition: aiResult.condition } : {}),
      disease: aiResult.disease,
      confidence: aiResult.confidence,
      severity: aiResult.severity,
      recommendation: aiResult.recommendation,
      ...(aiResult.limitation ? { limitation: aiResult.limitation } : {}),
      ...(typeof aiResult.isHealthy === 'boolean' ? { isHealthy: aiResult.isHealthy } : {}),
      ...(aiResult.topPredictions ? { topPredictions: aiResult.topPredictions } : {}),
      modelConfigured: aiResult.modelConfigured,
    });
  } catch (error: any) {
    console.error('[CropController] Error:', error?.message || error);
    res.status(500).json({ message: 'Server error during crop analysis', error: error?.message });
  }
};

/**
 * PATCH /api/crop/history/:imageId
 * Updates the saved AI analysis for an existing crop image owned by the user.
 */
export const updateCropAnalysis = async (req: Request, res: Response): Promise<void> => {
  try {
    const userId = (req as any).user?.id || (req as any).user?._id;
    const rawImageId = req.params.imageId;
    const imageId = Array.isArray(rawImageId) ? rawImageId[0] : rawImageId;
    if (!imageId) {
      res.status(400).json({ message: 'Invalid imageId' });
      return;
    }

    const parsed = clientAnalysisSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ message: 'Invalid analysis payload', errors: parsed.error.flatten() });
      return;
    }

    const image = await CropImage.findOne({ imageId, ownerId: userId }).lean();
    if (!image) {
      res.status(404).json({ message: 'Crop scan record not found' });
      return;
    }

    const data = parsed.data;
    const analysis = await DiseaseAnalysis.findOneAndUpdate(
      { imageId },
      {
        $set: {
          ownerId: userId,
          ...(data.detectionMode !== undefined ? { detectionMode: data.detectionMode } : {}),
          ...(data.status !== undefined ? { status: data.status } : {}),
          ...(data.reasonCode !== undefined ? { reasonCode: data.reasonCode } : {}),
          ...(data.predictedClass !== undefined ? { predictedClass: data.predictedClass } : {}),
          ...(data.crop !== undefined ? { crop: data.crop } : {}),
          ...(data.cropConfidence !== undefined ? { cropConfidence: data.cropConfidence } : {}),
          ...(data.condition !== undefined ? { condition: data.condition } : {}),
          disease: data.disease,
          confidence: data.confidence,
          severity: data.severity,
          recommendation: data.recommendation,
          ...(data.limitation !== undefined ? { limitation: data.limitation } : {}),
          ...(data.isHealthy !== undefined ? { isHealthy: data.isHealthy } : {}),
          ...(data.topPredictions !== undefined ? { topPredictions: data.topPredictions } : {}),
          analyzedAt: new Date(),
        },
      },
      { new: true, upsert: true }
    ).lean();

    res.json({ imageId, analysis });
  } catch (error) {
    console.error('[CropController] Update analysis error:', error);
    res.status(500).json({ message: 'Server error', error });
  }
};

/**
 * GET /api/crop/history
 * Returns the authenticated user's crop image + analysis history.
 */
export const getCropHistory = async (req: Request, res: Response): Promise<void> => {
  try {
    const userId = (req as any).user?.id || (req as any).user?._id;
    const limit = Math.min(parseInt(req.query.limit as string) || 20, 100);

    const images = await CropImage.find({ ownerId: userId })
      .sort({ createdAt: -1 })
      .limit(limit)
      .lean();

    const imageIds = images.map((img) => img.imageId);
    const analyses = await DiseaseAnalysis.find({ imageId: { $in: imageIds } }).lean();

    const analysisMap = new Map(analyses.map((a) => [a.imageId, a]));

    const result = images.map((img) => ({
      imageId: img.imageId,
      imageUrl: img.imageUrl,
      capturedAt: img.capturedAt,
      analysis: analysisMap.get(img.imageId) || null,
    }));

    res.json({ count: result.length, records: result });
  } catch (error) {
    console.error('[CropController] History error:', error);
    res.status(500).json({ message: 'Server error', error });
  }
};
