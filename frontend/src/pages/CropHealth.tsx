import React, { useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Camera, RotateCcw, Leaf, Upload, Loader2, AlertTriangle,
  Microscope, ChevronRight, Clock, ImageOff, RefreshCw,
  Calendar, Sparkles, UploadCloud, Sprout, CheckCircle2, ShieldAlert, Apple
} from 'lucide-react';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { cn } from '@/utils';
import { captureImage, normalizeImageForInference } from '@/services/cameraService';
import { SUPPORTED_CROPS, PRODUCE_CATEGORIES, type DetectionMode } from '@/services/plantDiseaseApi';
import { DiseaseResultCard } from '@/components/DiseaseResultCard';
import { DetectionModeSwitch } from '@/components/DetectionModeSwitch';
import { useCropUpload, useCropHistory, useReanalyzeCrop } from '@/hooks/useCropAnalysis';
import type { AnalysisResult, CropHistoryRecord } from '@/hooks/useCropAnalysis';
import { toast } from 'sonner';

function parseScanSummary(record: CropHistoryRecord) {
  const analysis = record.analysis;
  if (!analysis) {
    return {
      crop: undefined,
      disease: 'Pending analysis',
      isUnknown: true,
      isHealthy: false,
      title: 'Pending analysis',
    };
  }

  let crop = analysis.crop ?? undefined;
  let disease = analysis.disease;
  if (!crop && disease.includes('___')) {
    const [rawCrop, rawDisease] = disease.split('___');
    crop = rawCrop?.replace(/_/g, ' ').trim();
    disease = rawDisease?.replace(/_/g, ' ').trim() || disease;
  }

  const status = analysis.status;
  const isProduce =
    analysis.detectionMode === 'produce' ||
    (!!analysis.predictedClass && analysis.predictedClass.includes('__') && !analysis.predictedClass.includes('___'));
  const isUnknown =
    status === 'rejected' ||
    status === 'uncertain' ||
    !disease ||
    disease === 'Unknown' ||
    disease === 'Uncertain';
  const isHealthy = analysis.isHealthy ?? disease.toLowerCase() === 'healthy';
  const title =
    (status === 'crop_only' || status === 'produce_only') && crop
      ? `${crop} — Needs clearer photo`
      : isUnknown
      ? 'Unknown / Uncertain'
      : crop
      ? `${crop} — ${disease}`
      : disease;

  return { crop, disease, isUnknown, isHealthy, isProduce, title };
}

type FlowState = 'idle' | 'captured' | 'uploading' | 'analyzing' | 'result' | 'error';

const CropHealth: React.FC = () => {
  const [mode, setMode] = useState<DetectionMode>('leaf');
  const [flowState, setFlowState] = useState<FlowState>('idle');
  const [capturedImageUrl, setCapturedImageUrl] = useState<string | null>(null);
  const [capturedBase64, setCapturedBase64] = useState<string | null>(null);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [expectedCrop, setExpectedCrop] = useState<string>('auto');
  const [selectedScan, setSelectedScan] = useState<CropHistoryRecord | null>(null);
  const [showAllScans, setShowAllScans] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const isProduce = mode === 'produce';
  const categoryList = isProduce ? PRODUCE_CATEGORIES : SUPPORTED_CROPS;

  const handleModeChange = (nextMode: DetectionMode) => {
    if (nextMode === mode) return;
    setMode(nextMode);
    setExpectedCrop('auto');
    setCapturedImageUrl(null);
    setCapturedBase64(null);
    setResult(null);
    setCameraError(null);
    setFlowState('idle');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const { mutateAsync: uploadAndAnalyze } = useCropUpload();
  const { data: historyData, isLoading: isHistoryLoading, refetch: refetchHistory } = useCropHistory();
  const { mutateAsync: reanalyzeCrop, isPending: isReanalyzing } = useReanalyzeCrop();

  const handleCapture = async () => {
    setCameraError(null);
    const cameraResult = await captureImage();

    if (!cameraResult.success || !cameraResult.image) {
      if (cameraResult.error !== 'USER_CANCELLED') {
        setCameraError(cameraResult.errorMessage || 'Failed to capture image.');
        setFlowState('error');
      }
      return;
    }

    setCapturedImageUrl(cameraResult.image.dataUrl);
    setCapturedBase64(cameraResult.image.base64);
    setResult(null);
    setFlowState('captured');
  };

  const handleFileSelected = async (file: File) => {
    const validTypes = ['image/jpeg', 'image/png', 'image/webp'];
    if (!validTypes.includes(file.type)) {
      toast.error('Invalid file type', { description: 'Please choose a JPG, PNG, or WEBP leaf photo.' });
      return;
    }
    if (file.size > 12 * 1024 * 1024) {
      toast.error('File too large', { description: 'Maximum image size is 12 MB.' });
      return;
    }
    try {
      const normalized = await normalizeImageForInference(file, 1024, 0.86);
      setCameraError(null);
      setResult(null);
      setCapturedImageUrl(normalized.dataUrl);
      setCapturedBase64(normalized.base64);
      setFlowState('captured');
    } catch {
      toast.error('Invalid image', { description: 'Could not decode this image file. Please try another photo.' });
    }
  };

  const handleRetake = () => {
    setCapturedImageUrl(null);
    setCapturedBase64(null);
    setResult(null);
    setCameraError(null);
    setFlowState('idle');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleAnalyze = async () => {
    if (!capturedBase64) return;
    try {
      setFlowState('uploading');
      await new Promise((r) => setTimeout(r, 350));
      setFlowState('analyzing');

      const analysisResult = await uploadAndAnalyze({
        imageBase64: capturedBase64,
        capturedAt: new Date().toISOString(),
        expectedCrop: expectedCrop === 'auto' ? undefined : expectedCrop,
        mode,
      });

      setResult(analysisResult);
      setFlowState('result');

      if (analysisResult.status === 'rejected' || analysisResult.status === 'uncertain') {
        toast.warning(isProduce ? 'Unable to identify produce reliably' : 'Unable to identify plant reliably', {
          description: analysisResult.recommendation,
        });
      } else if (analysisResult.status === 'crop_only' || analysisResult.status === 'produce_only') {
        toast.warning(`${isProduce ? 'Produce' : 'Crop'} identified: ${analysisResult.crop}`, {
          description: isProduce
            ? 'Fresh/Healthy vs. Rotten condition was uncertain. Try a clearer photo.'
            : 'Disease prediction was uncertain. Please try a closer leaf photo.',
        });
      } else if (analysisResult.disease === 'Healthy') {
        toast.success(`${analysisResult.crop || (isProduce ? 'Produce' : 'Crop')} looks healthy!`, {
          description: isProduce
            ? 'Fresh surface appearance detected.'
            : 'No disease detected in the analyzed leaf.',
        });
      } else {
        toast.error(`${analysisResult.crop ? `${analysisResult.crop}: ` : ''}${analysisResult.disease}`, {
          description: isProduce
            ? 'Visible spoilage/rotten condition detected. Review handling tips below.'
            : 'Check treatment and prevention guidance below.',
          duration: 6000,
        });
      }
    } catch (err: any) {
      const msg = err?.response?.data?.message || err?.message || 'Analysis failed. Please try again.';
      setCameraError(msg);
      setFlowState('error');
    }
  };

  const handleReanalyzeSelected = async () => {
    if (!selectedScan || !selectedScan.imageUrl) return;
    const scanMode: DetectionMode =
      selectedScan.analysis?.detectionMode === 'produce'
        ? 'produce'
        : isProduce
        ? 'produce'
        : 'leaf';
    try {
      const updatedAnalysis = await reanalyzeCrop({
        imageId: selectedScan.imageId,
        imageUrl: selectedScan.imageUrl,
        expectedCrop: expectedCrop === 'auto' ? undefined : expectedCrop,
        mode: scanMode,
      });
      setSelectedScan((prev) => (prev ? { ...prev, analysis: updatedAnalysis } : prev));
      toast.success('Scan re-analyzed', {
        description: updatedAnalysis.crop
          ? `${updatedAnalysis.crop} — ${updatedAnalysis.disease} (${updatedAnalysis.confidence}%)`
          : updatedAnalysis.recommendation,
      });
    } catch (err: any) {
      toast.error('Re-analysis failed', {
        description: err?.message || 'Could not re-analyze this image. Please try again.',
      });
    }
  };

  return (
    <div className="space-y-6 pb-8">
      {/* ── Hero Banner ── */}
      <div className="rounded-2xl border border-primary/15 bg-gradient-to-br from-primary/10 via-card to-card p-5 sm:p-6 shadow-xs space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-primary/15 px-3 py-1 text-xs font-semibold text-primary">
              {isProduce ? (
                <><Apple className="h-3.5 w-3.5" /> Fruit &amp; Vegetable Quality (14 Produce · Healthy vs Rotten)</>
              ) : (
                <><Sprout className="h-3.5 w-3.5" /> Multi-Crop Leaf Diagnostics (14 Crops · 38 Classes)</>
              )}
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
              {isProduce ? 'Fruit & Vegetable Scanner' : 'Crop Health Scanner'}
            </h1>
            <p className="text-sm text-muted-foreground max-w-2xl">
              {isProduce
                ? 'Capture or upload an image of a fruit or vegetable to identify the produce item and classify Healthy vs Rotten condition.'
                : 'Capture or upload a close-up leaf photo. Our MobileNetV2 pipeline checks photo quality, identifies the crop automatically, and diagnoses crop-specific diseases.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5 max-w-sm">
            {categoryList.map((c) => (
              <Badge key={c.key} variant="secondary" className="text-[11px] font-medium">
                {c.display}
              </Badge>
            ))}
          </div>
        </div>

        <DetectionModeSwitch
          mode={mode}
          onChange={handleModeChange}
          disabled={flowState === 'uploading' || flowState === 'analyzing'}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* ── Left: Camera / Image Upload & Preview ── */}
        <div className="lg:col-span-6 space-y-4">
          <Card className="overflow-hidden border-primary/15 shadow-sm">
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-2">
                    <Camera className="h-5 w-5 text-primary" />
                    {isProduce ? 'Produce Image Input' : 'Leaf Image Input'}
                  </CardTitle>
                  <CardDescription>
                    {isProduce
                      ? 'Hold the camera close so 1 fruit or vegetable fills ~65-80% of the center frame'
                      : 'Take a sharp close-up so 1 leaf fills ~65-80% of the frame against a clean background'}
                  </CardDescription>
                </div>
                {flowState === 'result' && result && result.status === 'ok' && (
                  <Badge
                    variant={result.disease === 'Healthy' ? 'default' : 'destructive'}
                    className={cn(
                      'text-xs py-1 px-2.5',
                      result.disease === 'Healthy' && 'bg-emerald-600 text-white'
                    )}
                  >
                    {result.disease === 'Healthy' ? (
                      <><CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Healthy</>
                    ) : isProduce ? (
                      <><ShieldAlert className="w-3.5 h-3.5 mr-1" /> Rotten</>
                    ) : (
                      <><ShieldAlert className="w-3.5 h-3.5 mr-1" /> Disease Detected</>
                    )}
                  </Badge>
                )}
              </div>
            </CardHeader>

            <CardContent className="space-y-4">
              {/* Optional Secondary Verification Selector */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-xl bg-muted/40 border border-border/60 p-3">
                <div>
                  <label htmlFor="expected-crop-select" className="text-xs font-semibold text-foreground block">
                    {isProduce ? 'Produce Verification (Optional)' : 'Crop Verification (Optional)'}
                  </label>
                  <p className="text-[11px] text-muted-foreground">
                    {isProduce
                      ? 'Leave on Auto-detect or choose a fruit/vegetable to cross-check AI identification.'
                      : 'Leave on Auto-detect or choose a crop to cross-check AI identification.'}
                  </p>
                </div>
                <select
                  id="expected-crop-select"
                  value={expectedCrop}
                  onChange={(e) => setExpectedCrop(e.target.value)}
                  className="h-9 rounded-lg border border-input bg-background px-3 text-xs font-medium text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                >
                  <option value="auto">
                    {isProduce ? 'Auto-detect (All 14 Produce)' : 'Auto-detect (All 14 Crops)'}
                  </option>
                  {categoryList.map((c) => (
                    <option key={c.key} value={c.key}>
                      {c.display}
                    </option>
                  ))}
                </select>
              </div>

              {/* Image Preview Area */}
              <div
                onDragOver={(e) => { e.preventDefault(); e.stopPropagation(); }}
                onDrop={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  const file = e.dataTransfer.files?.[0];
                  if (file) handleFileSelected(file);
                }}
                className="relative rounded-xl overflow-hidden border border-border/60 bg-muted/30 aspect-video flex items-center justify-center"
              >
                <AnimatePresence mode="wait">
                  {flowState === 'idle' && !capturedImageUrl && (
                    <motion.div
                      key="idle"
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      exit={{ opacity: 0 }}
                      className="flex flex-col items-center justify-center gap-3 p-6 text-center"
                    >
                      <div className="w-16 h-16 rounded-2xl bg-primary/10 flex items-center justify-center">
                        {isProduce ? <Apple className="h-8 w-8 text-primary" /> : <Leaf className="h-8 w-8 text-primary" />}
                      </div>
                      <div>
                        <p className="text-base font-semibold text-foreground">
                          {isProduce ? 'No fruit or vegetable selected' : 'No leaf image selected'}
                        </p>
                        <p className="text-xs text-muted-foreground mt-1">
                          {isProduce
                            ? 'Use your phone camera, browse files, or drag & drop a produce photo here'
                            : 'Use your phone camera, browse files, or drag & drop a leaf photo here'}
                        </p>
                      </div>
                    </motion.div>
                  )}

                  {capturedImageUrl && (
                    <motion.img
                      key="image"
                      initial={{ opacity: 0, scale: 0.96 }}
                      animate={{ opacity: 1, scale: 1 }}
                      exit={{ opacity: 0 }}
                      src={capturedImageUrl}
                      alt="Captured crop leaf"
                      className="w-full h-full object-contain bg-black/10"
                    />
                  )}

                  {(flowState === 'uploading' || flowState === 'analyzing') && (
                    <motion.div
                      key="processing"
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      className="absolute inset-0 bg-black/65 backdrop-blur-sm flex flex-col items-center justify-center gap-3 text-center px-4"
                    >
                      {flowState === 'uploading' ? (
                        <Upload className="h-9 w-9 text-white animate-bounce" />
                      ) : (
                        <Microscope className="h-9 w-9 text-emerald-400 animate-pulse" />
                      )}
                      <p className="text-white font-semibold text-base">
                        {flowState === 'uploading'
                          ? 'Validating & preparing photo...'
                          : isProduce
                          ? 'Identifying produce & checking condition...'
                          : 'Identifying crop & scanning for diseases...'}
                      </p>
                      <p className="text-white/75 text-xs">
                        {isProduce
                          ? 'Running quality check, 14-produce classifier & confidence gates'
                          : 'Running quality check, 14-crop classifier & confidence gates'}
                      </p>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>

              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) handleFileSelected(file);
                }}
              />

              {cameraError && flowState === 'error' && (
                <div className="flex items-start gap-3 p-3 bg-destructive/10 border border-destructive/30 rounded-xl text-destructive text-sm">
                  <AlertTriangle className="h-5 w-5 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-medium">Analysis Failed</p>
                    <p className="text-xs opacity-90 mt-0.5">{cameraError}</p>
                  </div>
                </div>
              )}

              {/* Action Buttons */}
              <div className="flex flex-col sm:flex-row gap-2.5">
                {(flowState === 'idle' || (flowState === 'error' && !capturedImageUrl)) && (
                  <>
                    <Button
                      id="capture-crop-btn"
                      onClick={handleCapture}
                      className="flex-1 gap-2 h-11 font-semibold"
                    >
                      <Camera className="h-4.5 w-4.5" />
                      {isProduce ? 'Capture Produce Photo' : 'Capture Leaf Photo'}
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => fileInputRef.current?.click()}
                      className="flex-1 gap-2 h-11 font-medium"
                    >
                      <UploadCloud className="h-4.5 w-4.5" />
                      Upload from Device
                    </Button>
                  </>
                )}

                {(flowState === 'captured' || (flowState === 'error' && capturedImageUrl)) && (
                  <>
                    <Button
                      id="retake-btn"
                      onClick={handleRetake}
                      variant="outline"
                      className="flex-1 gap-2 h-11"
                    >
                      <RotateCcw className="h-4 w-4" />
                      Retake
                    </Button>
                    <Button
                      id="analyze-btn"
                      onClick={handleAnalyze}
                      className="flex-1 gap-2 h-11 font-semibold"
                    >
                      <Microscope className="h-4.5 w-4.5" />
                      {flowState === 'error' ? 'Retry Analysis' : isProduce ? 'Analyze Produce' : 'Analyze Leaf'}
                    </Button>
                  </>
                )}

                {(flowState === 'uploading' || flowState === 'analyzing') && (
                  <Button className="w-full h-11" disabled>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    {flowState === 'uploading' ? 'Preparing...' : 'Analyzing...'}
                  </Button>
                )}

                {flowState === 'result' && (
                  <Button
                    id="new-capture-btn"
                    onClick={handleRetake}
                    variant="outline"
                    className="w-full gap-2 h-11"
                  >
                    <Camera className="h-4 w-4" />
                    {isProduce ? 'Scan Another Item' : 'Scan Another Leaf'}
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Recent Scans History */}
          <Card className="shadow-sm border-border/70">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-base flex items-center gap-2">
                  <Clock className="h-4 w-4 text-primary" />
                  Recent Scans
                  {historyData && historyData.records.length > 0 && (
                    <Badge variant="secondary" className="text-xs font-normal">
                      {historyData.records.length}
                    </Badge>
                  )}
                </CardTitle>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8"
                  onClick={() => refetchHistory()}
                  aria-label="Refresh scan history"
                >
                  <RefreshCw className="h-3.5 w-3.5 text-muted-foreground" />
                </Button>
              </div>
              <CardDescription className="text-xs">
                Tap any scan to view the full crop diagnosis, symptoms, and care guide
              </CardDescription>
            </CardHeader>
            <CardContent>
              {isHistoryLoading ? (
                <div className="flex items-center justify-center py-8">
                  <Loader2 className="h-6 w-6 animate-spin text-primary" />
                </div>
              ) : !historyData || historyData.records.length === 0 ? (
                <div className="flex flex-col items-center justify-center py-8 gap-2 text-center">
                  <ImageOff className="h-8 w-8 text-muted-foreground/50" />
                  <p className="text-sm text-muted-foreground">No scan history yet</p>
                </div>
              ) : (
                <div className="space-y-2">
                  {(showAllScans ? historyData.records : historyData.records.slice(0, 5)).map((record) => {
                    const summary = parseScanSummary(record);
                    return (
                      <button
                        type="button"
                        key={record.imageId}
                        onClick={() => setSelectedScan(record)}
                        className="w-full text-left flex items-center gap-3 p-2.5 rounded-xl hover:bg-accent active:bg-accent/80 transition-colors cursor-pointer border border-transparent hover:border-border/60"
                      >
                        <div className="w-14 h-11 rounded-lg overflow-hidden shrink-0 border border-border/50 bg-muted">
                          {record.imageUrl ? (
                            <img
                              src={record.imageUrl}
                              alt={summary.title}
                              className="w-full h-full object-cover"
                            />
                          ) : (
                            <div className="w-full h-full flex items-center justify-center">
                              <ImageOff className="h-4 w-4 text-muted-foreground" />
                            </div>
                          )}
                        </div>
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-1.5">
                            <p className="text-sm font-medium truncate">{summary.title}</p>
                            {summary.isProduce && (
                              <Badge variant="outline" className="text-[10px] px-1.5 py-0 h-4 shrink-0">
                                Produce
                              </Badge>
                            )}
                          </div>
                          <p className="text-xs text-muted-foreground truncate">
                            {new Date(record.capturedAt).toLocaleDateString('en-US', {
                              month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
                            })}
                            {record.analysis && record.analysis.confidence > 0
                              ? ` · ${record.analysis.confidence}%`
                              : ''}
                          </p>
                        </div>
                        <div className="shrink-0 flex items-center gap-2">
                          <div
                            className={cn(
                              'w-2.5 h-2.5 rounded-full',
                              summary.isUnknown
                                ? 'bg-amber-500'
                                : summary.isHealthy
                                ? 'bg-emerald-500'
                                : 'bg-red-500'
                            )}
                          />
                          <ChevronRight className="h-4 w-4 text-muted-foreground" />
                        </div>
                      </button>
                    );
                  })}

                  {historyData.records.length > 5 && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="w-full mt-2 text-xs text-muted-foreground"
                      onClick={() => setShowAllScans((prev) => !prev)}
                    >
                      {showAllScans
                        ? 'Show Recent 5'
                        : `View All ${historyData.records.length} Scans`}
                    </Button>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* ── Right: Rich AI Diagnosis Card ── */}
        <div className="lg:col-span-6">
          <Card className="shadow-sm border-primary/15 h-full">
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2">
                <Microscope className="w-5 h-5 text-primary" />
                {isProduce ? 'Produce Quality & Handling Guide' : 'AI Diagnosis & Treatment Guide'}
              </CardTitle>
              <CardDescription>
                {isProduce
                  ? 'Produce recognition, Healthy vs Rotten condition & storage guidance'
                  : 'Consistent crop identification, confidence validation & actionable guidance'}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {flowState === 'idle' && (
                <div className="flex flex-col items-center justify-center py-14 gap-3 text-center">
                  <div className="w-16 h-16 rounded-2xl bg-muted flex items-center justify-center">
                    <Camera className="h-8 w-8 text-muted-foreground" />
                  </div>
                  <p className="text-sm font-medium text-foreground">
                    {isProduce ? 'Ready for produce inspection' : 'Ready for leaf inspection'}
                  </p>
                  <p className="text-xs text-muted-foreground max-w-xs">
                    {isProduce
                      ? 'Capture or upload a clear photo of any supported fruit or vegetable to classify Healthy vs Rotten condition.'
                      : 'Capture or upload a clear photo of any of the 14 supported crops to receive AI results.'}
                  </p>
                </div>
              )}

              {flowState === 'captured' && (
                <div className="flex flex-col items-center justify-center py-14 gap-3 text-center">
                  <div className="w-16 h-16 rounded-2xl bg-primary/10 flex items-center justify-center">
                    <CheckCircle2 className="h-8 w-8 text-primary" />
                  </div>
                  <p className="font-medium text-foreground">
                    {isProduce ? 'Produce Photo Ready' : 'Leaf Photo Ready'}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {isProduce
                      ? 'Tap "Analyze Produce" to identify the item and check Healthy vs Rotten status.'
                      : 'Tap "Analyze Leaf" to run quality checks and multi-crop diagnosis.'}
                  </p>
                </div>
              )}

              {(flowState === 'uploading' || flowState === 'analyzing') && (
                <div className="flex flex-col items-center justify-center py-14 gap-4 text-center">
                  <Loader2 className="h-10 w-10 animate-spin text-primary" />
                  <div>
                    <p className="text-sm font-medium text-foreground">
                      {flowState === 'uploading' ? 'Checking image quality...' : 'Running MobileNetV2 multi-crop inference...'}
                    </p>
                    <p className="text-xs text-muted-foreground mt-1">
                      First cold-start request on Render may take up to 90 seconds.
                    </p>
                  </div>
                </div>
              )}

              {flowState === 'error' && (
                <div className="flex flex-col items-center justify-center py-14 gap-3 text-center">
                  <AlertTriangle className="h-10 w-10 text-destructive" />
                  <p className="text-sm text-muted-foreground">
                    Analysis could not be completed. Check your connection and retry.
                  </p>
                </div>
              )}

              {flowState === 'result' && result && (
                <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
                  <DiseaseResultCard analysis={result} />
                </motion.div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* ── Scan History Detail Dialog ── */}
      <Dialog open={!!selectedScan} onOpenChange={(open) => !open && setSelectedScan(null)}>
        <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
          {selectedScan && (() => {
            const summary = parseScanSummary(selectedScan);
            const scanAnalysis = selectedScan.analysis;

            return (
              <>
                <DialogHeader>
                  <DialogTitle className="flex items-center gap-2 pr-6">
                    <Leaf className="h-5 w-5 text-primary shrink-0" />
                    <span className="truncate">{summary.title}</span>
                  </DialogTitle>
                  <DialogDescription className="flex items-center gap-1.5 text-xs">
                    <Calendar className="h-3.5 w-3.5" />
                    Captured {new Date(selectedScan.capturedAt).toLocaleString('en-US', {
                      dateStyle: 'medium',
                      timeStyle: 'short',
                    })}
                  </DialogDescription>
                </DialogHeader>

                <div className="space-y-4">
                  <div className="relative rounded-xl overflow-hidden border border-border/50 bg-muted/30 max-h-64 flex items-center justify-center">
                    {selectedScan.imageUrl ? (
                      <img
                        src={selectedScan.imageUrl}
                        alt={summary.title}
                        className="w-full max-h-64 object-contain"
                      />
                    ) : (
                      <div className="py-12 flex flex-col items-center gap-2 text-muted-foreground">
                        <ImageOff className="h-8 w-8" />
                        <span className="text-xs">Image unavailable</span>
                      </div>
                    )}
                  </div>

                  {scanAnalysis ? (
                    <DiseaseResultCard analysis={scanAnalysis} compact />
                  ) : (
                    <div className="p-3.5 rounded-xl bg-muted/40 border border-border/50 text-sm text-muted-foreground">
                      No AI diagnosis details were stored for this capture yet.
                    </div>
                  )}

                  {summary.isUnknown && selectedScan.imageUrl && (
                    <Button
                      type="button"
                      onClick={handleReanalyzeSelected}
                      disabled={isReanalyzing}
                      className="w-full gap-2"
                    >
                      {isReanalyzing ? (
                        <><Loader2 className="h-4 w-4 animate-spin" /> Re-analyzing crop image...</>
                      ) : (
                        <><Sparkles className="h-4 w-4" /> Re-analyze with AI</>
                      )}
                    </Button>
                  )}

                  <div className="pt-2 border-t border-border/50 text-xs text-muted-foreground space-y-1">
                    {scanAnalysis?.analyzedAt && (
                      <div className="flex justify-between gap-2">
                        <span>Analyzed At</span>
                        <span className="text-foreground/80">
                          {new Date(scanAnalysis.analyzedAt).toLocaleString('en-US', {
                            dateStyle: 'medium',
                            timeStyle: 'short',
                          })}
                        </span>
                      </div>
                    )}
                    <div className="flex justify-between gap-2">
                      <span>Scan ID</span>
                      <span className="font-mono text-[11px] truncate max-w-[220px]">
                        {selectedScan.imageId}
                      </span>
                    </div>
                  </div>
                </div>
              </>
            );
          })()}
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default CropHealth;
