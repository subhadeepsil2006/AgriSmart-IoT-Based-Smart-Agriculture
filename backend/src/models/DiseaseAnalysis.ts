import mongoose, { Document, Schema } from 'mongoose';

export interface ITopPrediction {
  predicted_class: string;
  confidence: number;
  crop: string;
  disease: string;
  is_healthy: boolean;
}

export interface IDiseaseAnalysis extends Document {
  imageId: string;
  ownerId: mongoose.Types.ObjectId;
  detectionMode?: 'leaf' | 'produce';
  status?: 'ok' | 'crop_only' | 'produce_only' | 'uncertain' | 'rejected';
  reasonCode?: string;
  predictedClass?: string;
  crop?: string;
  cropConfidence?: number;
  condition?: string;
  disease: string;
  confidence: number;
  severity: 'Low' | 'Moderate' | 'High' | 'None';
  recommendation: string;
  limitation?: string;
  isHealthy?: boolean;
  topPredictions?: ITopPrediction[];
  analyzedAt: Date;
}

const TopPredictionSchema = new Schema<ITopPrediction>(
  {
    predicted_class: { type: String, required: true },
    confidence: { type: Number, required: true },
    crop: { type: String, required: true },
    disease: { type: String, required: true },
    is_healthy: { type: Boolean, required: true },
  },
  { _id: false }
);

const DiseaseAnalysisSchema = new Schema<IDiseaseAnalysis>(
  {
    imageId: { type: String, required: true, unique: true },
    ownerId: { type: Schema.Types.ObjectId, ref: 'User', required: true, index: true },
    detectionMode: { type: String, enum: ['leaf', 'produce'], default: 'leaf' },
    status: { type: String, enum: ['ok', 'crop_only', 'produce_only', 'uncertain', 'rejected'] },
    reasonCode: { type: String },
    predictedClass: { type: String },
    crop: { type: String },
    cropConfidence: { type: Number, min: 0, max: 100 },
    condition: { type: String },
    disease: { type: String, required: true },
    confidence: { type: Number, required: true, min: 0, max: 100 },
    severity: { type: String, enum: ['Low', 'Moderate', 'High', 'None'], required: true },
    recommendation: { type: String, required: true },
    limitation: { type: String },
    isHealthy: { type: Boolean },
    topPredictions: { type: [TopPredictionSchema], default: undefined },
    analyzedAt: { type: Date, default: Date.now },
  },
  { timestamps: true }
);

export default mongoose.model<IDiseaseAnalysis>('DiseaseAnalysis', DiseaseAnalysisSchema);
