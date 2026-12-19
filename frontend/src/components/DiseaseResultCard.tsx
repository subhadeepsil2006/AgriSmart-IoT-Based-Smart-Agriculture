import React from 'react';
import { Badge } from '@/components/ui/badge';
import {
  AlertTriangle,
  CheckCircle2,
  Info,
  Leaf,
  ShieldAlert,
  Sparkles,
  Sprout,
  Stethoscope,
} from 'lucide-react';
import { cn } from '@/utils';
import {
  DEFAULT_DISCLAIMER,
  DEFAULT_HEALTHY_MESSAGE,
  PRODUCE_DISCLAIMER,
  PRODUCE_HEALTHY_MESSAGE,
  getDiseaseInfoEntry,
  getProduceInfoEntry,
} from '@/services/plantDiseaseApi';
import type { CropAnalysisDetails } from '@/hooks/useCropAnalysis';

interface DiseaseResultCardProps {
  analysis: CropAnalysisDetails;
  compact?: boolean;
}

const getSeverityConfig = (severity?: string) => {
  switch (severity) {
    case 'High':
      return {
        color: 'bg-red-500/15 text-red-700 border-red-500/30 dark:text-red-400',
        bar: 'bg-red-500',
        width: '100%',
        label: 'High',
      };
    case 'Moderate':
      return {
        color: 'bg-amber-500/15 text-amber-700 border-amber-500/30 dark:text-amber-400',
        bar: 'bg-amber-500',
        width: '62%',
        label: 'Moderate',
      };
    case 'Low':
      return {
        color: 'bg-blue-500/15 text-blue-700 border-blue-500/30 dark:text-blue-400',
        bar: 'bg-blue-500',
        width: '32%',
        label: 'Low',
      };
    default:
      return {
        color: 'bg-emerald-500/15 text-emerald-700 border-emerald-500/30 dark:text-emerald-400',
        bar: 'bg-emerald-500',
        width: '12%',
        label: 'None',
      };
  }
};

export const DiseaseResultCard: React.FC<DiseaseResultCardProps> = ({ analysis, compact = false }) => {
  const isProduce =
    analysis.detectionMode === 'produce' ||
    (!!analysis.predictedClass && analysis.predictedClass.includes('__') && !analysis.predictedClass.includes('___'));
  const status = analysis.status ?? (analysis.disease === 'Unknown' ? 'uncertain' : 'ok');
  const info = isProduce ? null : (analysis.info ?? getDiseaseInfoEntry(analysis.predictedClass));
  const produceInfo = isProduce ? (analysis.produceInfo ?? getProduceInfoEntry(analysis.predictedClass)) : null;
  const isHealthy = analysis.isHealthy ?? (analysis.disease.toLowerCase() === 'healthy');
  const limitation = analysis.limitation ?? (isProduce ? produceInfo?.limitation : info?.limitation) ?? null;
  const disclaimer = analysis.disclaimer ?? (isProduce ? PRODUCE_DISCLAIMER : DEFAULT_DISCLAIMER);
  const warnings = analysis.quality?.warnings ?? [];
  const sev = getSeverityConfig(analysis.severity);

  return (
    <div className="space-y-4">
      {/* Quality diagnostic tips (non-blocking warnings for leaf captures) */}
      {!isProduce && warnings.includes('low_foliage_signal') && (
        <div className="flex items-start gap-2.5 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-800 dark:text-amber-300 text-xs">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>
            Low green foliage area detected. For best accuracy, frame a close-up of a single crop leaf rather than whole fruit, hands, or cluttered backgrounds. If checking a whole fruit or vegetable, switch to Fruit &amp; Vegetable Detection mode.
          </span>
        </div>
      )}

      {/* Optional crop verification mismatch */}
      {analysis.cropVerification?.note && (
        <div className="flex items-start gap-2.5 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-800 dark:text-amber-300 text-xs">
          <Info className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{analysis.cropVerification.note}</span>
        </div>
      )}

      {/* Rejected or Uncertain gate */}
      {(status === 'rejected' || status === 'uncertain') && (
        <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-amber-700 dark:text-amber-300 font-semibold text-sm">
              <AlertTriangle className="h-5 w-5 shrink-0" />
              {analysis.diagnostics?.cause_label ||
                (status === 'rejected' ? 'Image Quality Check Failed' : 'Uncertain Identification')}
            </div>
            {analysis.diagnostics?.cause && (
              <Badge variant="outline" className="text-[10px] border-amber-500/40 text-amber-800 dark:text-amber-300">
                {analysis.diagnostics.cause.replace(/_/g, ' ')}
              </Badge>
            )}
          </div>
          <p className="text-sm text-foreground/90 leading-relaxed">
            {analysis.diagnostics?.explanation || analysis.recommendation}
          </p>
          {analysis.diagnostics?.next_step && (
            <p className="text-xs text-muted-foreground leading-relaxed border-t border-amber-500/20 pt-2">
              <span className="font-medium text-foreground/80">Next step: </span>
              {analysis.diagnostics.next_step}
            </p>
          )}
          {(analysis.quality?.laplacian_variance !== undefined ||
            analysis.diagnostics?.ood_similarity !== undefined ||
            analysis.diagnostics?.category_confidence !== undefined) && (
            <p className="text-[11px] text-muted-foreground">
              {analysis.quality?.laplacian_variance !== undefined
                ? `Sharpness: ${analysis.quality.laplacian_variance} · Brightness: ${analysis.quality.mean_luminance}`
                : ''}
              {analysis.diagnostics?.category_confidence !== undefined
                ? `${analysis.quality?.laplacian_variance !== undefined ? ' · ' : ''}Confidence: ${analysis.diagnostics.category_confidence}% (min ${analysis.diagnostics.category_threshold ?? 70}%)`
                : ''}
              {analysis.diagnostics?.ood_similarity !== undefined
                ? ` · In-domain score: ${analysis.diagnostics.ood_similarity} (min ${analysis.diagnostics.ood_threshold ?? 0.54})`
                : ''}
            </p>
          )}
        </div>
      )}

      {/* Crop-only / Produce-only gate */}
      {(status === 'crop_only' || status === 'produce_only') && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25">
            <div className="flex items-center gap-2.5">
              <div className="p-2 rounded-lg bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">
                <Sprout className="h-5 w-5" />
              </div>
              <div>
                <p className="text-[11px] uppercase tracking-wider text-muted-foreground">
                  {isProduce ? 'Identified Produce' : 'Identified Crop'}
                </p>
                <p className="text-lg font-bold text-foreground">{analysis.crop || 'Unknown'}</p>
              </div>
            </div>
            {typeof analysis.cropConfidence === 'number' && (
              <Badge variant="outline" className="border-emerald-500/40 text-emerald-700 dark:text-emerald-300">
                {analysis.cropConfidence}% {isProduce ? 'produce confidence' : 'crop confidence'}
              </Badge>
            )}
          </div>

          <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-sm text-foreground/90 flex items-start gap-2.5">
            <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
            <span>{analysis.recommendation}</span>
          </div>
        </div>
      )}

      {/* Full confirmed result */}
      {status === 'ok' && (
        <>
          <div className="flex flex-wrap items-start justify-between gap-3 p-4 rounded-xl bg-gradient-to-br from-primary/10 via-primary/5 to-transparent border border-primary/20">
            <div className="space-y-1">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-primary">
                <Sprout className="h-3.5 w-3.5" />
                <span>
                  {isProduce ? 'Produce' : 'Crop'}: {analysis.crop || produceInfo?.produce || info?.crop || 'Identified'}
                </span>
                {typeof analysis.cropConfidence === 'number' && (
                  <span className="text-muted-foreground font-normal">({analysis.cropConfidence}%)</span>
                )}
              </div>
              <p className={cn('font-bold text-foreground leading-tight', compact ? 'text-xl' : 'text-2xl')}>
                {isProduce
                  ? isHealthy
                    ? 'Healthy / Fresh'
                    : 'Rotten / Spoiled'
                  : isHealthy
                  ? 'Healthy Leaf'
                  : analysis.disease}
              </p>
              <p className="text-xs text-muted-foreground">
                {isProduce
                  ? isHealthy
                    ? PRODUCE_HEALTHY_MESSAGE
                    : produceInfo?.summary || analysis.recommendation
                  : isHealthy
                  ? DEFAULT_HEALTHY_MESSAGE
                  : info?.summary || analysis.recommendation}
              </p>
            </div>
            <Badge
              variant={isHealthy ? 'default' : 'destructive'}
              className={cn(
                'text-xs py-1 px-2.5 shrink-0',
                isHealthy && 'bg-emerald-600 hover:bg-emerald-700 text-white'
              )}
            >
              {isHealthy ? (
                <><CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Healthy</>
              ) : isProduce ? (
                <><ShieldAlert className="w-3.5 h-3.5 mr-1" /> Rotten</>
              ) : (
                <><ShieldAlert className="w-3.5 h-3.5 mr-1" /> Disease Detected</>
              )}
            </Badge>
          </div>

          {/* Confidence & Condition / Severity */}
          <div className="grid grid-cols-2 gap-3">
            <div className="p-3.5 rounded-xl bg-muted/40 border border-border/60">
              <p className="text-xs text-muted-foreground mb-1">Prediction Confidence</p>
              <p className="text-2xl font-bold text-primary">{analysis.confidence}%</p>
              <div className="mt-2 h-1.5 bg-muted rounded-full overflow-hidden">
                <div
                  className="h-full bg-primary rounded-full transition-all duration-700"
                  style={{ width: `${Math.min(100, Math.max(0, analysis.confidence))}%` }}
                />
              </div>
            </div>

            {isProduce ? (
              <div className="p-3.5 rounded-xl bg-muted/40 border border-border/60">
                <p className="text-xs text-muted-foreground mb-1.5">Visible Condition</p>
                <Badge
                  variant="outline"
                  className={cn(
                    'px-2.5 py-0.5 text-xs font-semibold',
                    isHealthy
                      ? 'bg-emerald-500/15 text-emerald-700 border-emerald-500/30 dark:text-emerald-400'
                      : 'bg-red-500/15 text-red-700 border-red-500/30 dark:text-red-400'
                  )}
                >
                  {isHealthy ? 'Healthy / Fresh' : 'Rotten / Spoiled'}
                </Badge>
                <p className="text-[11px] text-muted-foreground mt-2">
                  Surface quality check only
                </p>
              </div>
            ) : (
              <div className="p-3.5 rounded-xl bg-muted/40 border border-border/60">
                <p className="text-xs text-muted-foreground mb-1.5">Severity Level</p>
                <Badge variant="outline" className={cn('px-2 py-0.5 text-xs font-semibold', sev.color)}>
                  {sev.label}
                </Badge>
                <div className="mt-2.5 h-1.5 bg-muted rounded-full overflow-hidden">
                  <div className={cn('h-full rounded-full', sev.bar)} style={{ width: sev.width }} />
                </div>
              </div>
            )}
          </div>

          {/* Produce-specific visual condition details (no invented diseases) */}
          {isProduce && produceInfo && (
            <div className="space-y-3">
              {produceInfo.visible_indicators.length > 0 && (
                <div className="p-3.5 rounded-xl bg-card border border-border/60 space-y-1.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-foreground flex items-center gap-1.5">
                    <Stethoscope className="h-3.5 w-3.5 text-primary" /> Visible Condition Indicators
                  </p>
                  <ul className="list-disc pl-4 space-y-1 text-xs text-muted-foreground leading-relaxed">
                    {produceInfo.visible_indicators.map((item, i) => <li key={i}>{item}</li>)}
                  </ul>
                </div>
              )}

              {produceInfo.handling_guidance.length > 0 && (
                <div className="p-3.5 rounded-xl bg-primary/5 border border-primary/20 space-y-1.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-primary flex items-center gap-1.5">
                    <Sparkles className="h-3.5 w-3.5" /> Handling &amp; Storage Guidance
                  </p>
                  <ul className="list-disc pl-4 space-y-1 text-xs text-foreground/85 leading-relaxed">
                    {produceInfo.handling_guidance.map((item, i) => <li key={i}>{item}</li>)}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* Structured agronomic info for leaf disease mode */}
          {!isProduce && info && !isHealthy && (
            <div className="space-y-3">
              {info.symptoms.length > 0 && (
                <div className="p-3.5 rounded-xl bg-card border border-border/60 space-y-1.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-foreground flex items-center gap-1.5">
                    <Stethoscope className="h-3.5 w-3.5 text-primary" /> Symptoms
                  </p>
                  <ul className="list-disc pl-4 space-y-1 text-xs text-muted-foreground leading-relaxed">
                    {info.symptoms.map((item, i) => <li key={i}>{item}</li>)}
                  </ul>
                </div>
              )}

              {info.causes.length > 0 && (
                <div className="p-3.5 rounded-xl bg-card border border-border/60 space-y-1.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-foreground flex items-center gap-1.5">
                    <Info className="h-3.5 w-3.5 text-amber-500" /> Possible Causes
                  </p>
                  <ul className="list-disc pl-4 space-y-1 text-xs text-muted-foreground leading-relaxed">
                    {info.causes.map((item, i) => <li key={i}>{item}</li>)}
                  </ul>
                </div>
              )}

              {info.treatment.length > 0 && (
                <div className="p-3.5 rounded-xl bg-primary/5 border border-primary/20 space-y-1.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-primary flex items-center gap-1.5">
                    <Sparkles className="h-3.5 w-3.5" /> Recommended Treatment
                  </p>
                  <ul className="list-disc pl-4 space-y-1 text-xs text-foreground/85 leading-relaxed">
                    {info.treatment.map((item, i) => <li key={i}>{item}</li>)}
                  </ul>
                </div>
              )}

              {info.prevention.length > 0 && (
                <div className="p-3.5 rounded-xl bg-card border border-border/60 space-y-1.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-foreground flex items-center gap-1.5">
                    <Leaf className="h-3.5 w-3.5 text-emerald-500" /> Prevention Methods
                  </p>
                  <ul className="list-disc pl-4 space-y-1 text-xs text-muted-foreground leading-relaxed">
                    {info.prevention.map((item, i) => <li key={i}>{item}</li>)}
                  </ul>
                </div>
              )}
            </div>
          )}

          {/* Advice */}
          <div className="p-3.5 rounded-xl bg-primary/5 border border-primary/20 space-y-1">
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">
              {isProduce ? 'Quality & Handling Summary' : 'General Agricultural Advice'}
            </p>
            <p className="text-xs leading-relaxed text-foreground/90">
              {(isProduce ? produceInfo?.advice : info?.advice) || analysis.recommendation}
            </p>
          </div>
        </>
      )}

      {/* Dataset limitation notice */}
      {limitation && (
        <div className="flex items-start gap-2.5 p-3 rounded-xl bg-blue-500/10 border border-blue-500/25 text-xs text-blue-800 dark:text-blue-300">
          <Info className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{limitation}</span>
        </div>
      )}

      {/* Alternative predictions within crop/produce */}
      {analysis.topPredictions && analysis.topPredictions.length > 1 && (
        <div>
          <p className="text-xs text-muted-foreground mb-1.5 uppercase tracking-wide">
            {status === 'crop_only' || status === 'produce_only' ? 'Candidate Conditions' : 'Other Possibilities'}
          </p>
          <div className="space-y-1.5">
            {(status === 'crop_only' || status === 'produce_only' ? analysis.topPredictions : analysis.topPredictions.slice(1)).map((alt, idx) => (
              <div
                key={`${alt.predicted_class}-${idx}`}
                className="flex items-center justify-between text-xs p-2.5 rounded-lg bg-muted/40 border border-border/40"
              >
                <div>
                  <span className="font-medium text-foreground">{alt.crop}</span>
                  <span className="text-muted-foreground"> — {alt.disease}</span>
                </div>
                <span className="font-semibold text-foreground">{alt.confidence}%</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Disclaimer */}
      <p className="text-[11px] text-muted-foreground leading-relaxed border-t border-border/50 pt-2.5">
        {disclaimer}
      </p>
    </div>
  );
};
