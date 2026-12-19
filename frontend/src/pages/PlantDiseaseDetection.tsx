import React, { useState, useRef } from 'react';
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  Camera, Image as ImageIcon, RefreshCw, UploadCloud, Leaf,
  AlertTriangle, X, RotateCcw, Sprout, Microscope, Apple
} from 'lucide-react';
import {
  predictPlantDisease,
  predictProduce,
  SUPPORTED_CROPS,
  PRODUCE_CATEGORIES,
  type DetectionMode,
} from '@/services/plantDiseaseApi';
import { captureImage, normalizeImageForInference } from '@/services/cameraService';
import { mapPredictionToAnalysis, type CropAnalysisDetails } from '@/hooks/useCropAnalysis';
import { DiseaseResultCard } from '@/components/DiseaseResultCard';
import { DetectionModeSwitch } from '@/components/DetectionModeSwitch';

const PlantDiseaseDetection: React.FC = () => {
  const [mode, setMode] = useState<DetectionMode>('leaf');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [expectedCrop, setExpectedCrop] = useState<string>('auto');

  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysis, setAnalysis] = useState<CropAnalysisDetails | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const isProduce = mode === 'produce';
  const categoryList = isProduce ? PRODUCE_CATEGORIES : SUPPORTED_CROPS;

  const handleModeChange = (nextMode: DetectionMode) => {
    if (nextMode === mode) return;
    setMode(nextMode);
    setExpectedCrop('auto');
    setSelectedFile(null);
    setPreviewUrl(null);
    setAnalysis(null);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) processFile(file);
  };

  const processFile = async (file: File) => {
    const validTypes = ['image/jpeg', 'image/png', 'image/webp'];
    if (!validTypes.includes(file.type)) {
      setError('Invalid file type. Please upload a JPG, PNG, or WEBP image.');
      return;
    }
    if (file.size > 12 * 1024 * 1024) {
      setError('File is too large. Maximum size is 12 MB.');
      return;
    }

    try {
      const normalized = await normalizeImageForInference(file, 1024, 0.86);
      const resizedFile = new File(
        [normalized.blob],
        file.name.replace(/\.[^.]+$/, '.jpg'),
        { type: 'image/jpeg' }
      );
      setError(null);
      setAnalysis(null);
      setSelectedFile(resizedFile);
      setPreviewUrl(normalized.dataUrl);
    } catch {
      setError('Could not process this image file. Please try another photo.');
    }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      processFile(e.dataTransfer.files[0]);
      e.dataTransfer.clearData();
    }
  };

  const handleTakePhoto = async () => {
    setError(null);
    setAnalysis(null);
    const camResult = await captureImage();

    if (camResult.success && camResult.image) {
      try {
        const res = await fetch(camResult.image.dataUrl);
        const blob = await res.blob();
        const file = new File(
          [blob],
          `camera-capture-${Date.now()}.${camResult.image.format}`,
          { type: `image/${camResult.image.format}` }
        );
        processFile(file);
      } catch {
        setError('Failed to process captured image.');
      }
    } else if (camResult.error !== 'USER_CANCELLED') {
      setError(camResult.errorMessage || 'Failed to capture image.');
    }
  };

  const clearSelection = () => {
    setSelectedFile(null);
    setPreviewUrl(null);
    setAnalysis(null);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleAnalyze = async () => {
    if (!selectedFile) return;

    setIsAnalyzing(true);
    setError(null);
    setAnalysis(null);

    try {
      const targetCrop = expectedCrop === 'auto' ? undefined : expectedCrop;
      const data = isProduce
        ? await predictProduce(selectedFile, selectedFile.name, targetCrop)
        : await predictPlantDisease(selectedFile, selectedFile.name, targetCrop);
      setAnalysis(mapPredictionToAnalysis(data));
    } catch (err: any) {
      setError(err.message || 'An error occurred during analysis.');
    } finally {
      setIsAnalyzing(false);
    }
  };

  return (
    <div className="space-y-6 pb-8 max-w-6xl mx-auto">
      {/* Header Banner */}
      <div className="rounded-2xl border border-primary/15 bg-gradient-to-br from-primary/10 via-card to-card p-5 sm:p-6 shadow-xs space-y-4">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-1.5 rounded-full bg-primary/15 px-3 py-1 text-xs font-semibold text-primary">
              {isProduce ? (
                <><Apple className="h-3.5 w-3.5" /> 14 Produce Categories · Healthy vs Rotten AI</>
              ) : (
                <><Sprout className="h-3.5 w-3.5" /> 14-Crop · 38-Class Leaf Disease AI</>
              )}
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
              {isProduce ? 'Fruit & Vegetable AI Inspection' : 'Plant Disease AI Lab'}
            </h1>
            <p className="text-sm text-muted-foreground">
              {isProduce
                ? 'Upload or capture a fruit or vegetable photo for produce identification and Healthy vs Rotten quality classification.'
                : 'Drag & drop or capture a leaf photo for quality validation, crop recognition, and disease analysis.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5 max-w-sm">
            {categoryList.map((c) => (
              <Badge key={c.key} variant="secondary" className="text-[11px]">
                {c.display}
              </Badge>
            ))}
          </div>
        </div>

        <DetectionModeSwitch mode={mode} onChange={handleModeChange} disabled={isAnalyzing} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Image Input */}
        <div className="lg:col-span-5 space-y-4">
          <Card className="shadow-sm border-primary/15">
            <CardHeader className="pb-3">
              <CardTitle>Image Upload &amp; Capture</CardTitle>
              <CardDescription>
                {isProduce
                  ? 'Select or capture a close-up where 1 fruit or vegetable fills most of the frame.'
                  : 'Select or capture a sharp close-up where 1 crop leaf fills most of the frame.'}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {/* Optional crop / produce verification */}
              <div className="rounded-xl bg-muted/40 border border-border/60 p-3 space-y-1.5">
                <label htmlFor="pd-expected-crop" className="text-xs font-semibold text-foreground block">
                  {isProduce ? 'Produce Verification (Optional)' : 'Crop Verification (Optional)'}
                </label>
                <select
                  id="pd-expected-crop"
                  value={expectedCrop}
                  onChange={(e) => setExpectedCrop(e.target.value)}
                  className="w-full h-9 rounded-lg border border-input bg-background px-3 text-xs font-medium text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                >
                  <option value="auto">
                    {isProduce ? 'Auto-detect automatically (All 14 Produce)' : 'Auto-detect automatically (All 14 Crops)'}
                  </option>
                  {categoryList.map((c) => (
                    <option key={c.key} value={c.key}>
                      {c.display}
                    </option>
                  ))}
                </select>
              </div>

              {!previewUrl ? (
                <div
                  className="border-2 border-dashed border-primary/30 rounded-xl p-8 flex flex-col items-center justify-center text-center hover:bg-primary/5 transition-colors cursor-pointer min-h-[260px]"
                  onDragOver={(e) => { e.preventDefault(); e.stopPropagation(); }}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                  role="button"
                  tabIndex={0}
                  aria-label="Upload image area. Click or drag and drop an image here."
                  onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') fileInputRef.current?.click(); }}
                >
                  <div className="w-14 h-14 rounded-2xl bg-primary/10 flex items-center justify-center mb-3">
                    <UploadCloud className="h-7 w-7 text-primary" />
                  </div>
                  <p className="text-sm font-semibold text-foreground">
                    Drag &amp; drop {isProduce ? 'a fruit or vegetable photo' : 'a leaf image'}, or click to browse
                  </p>
                  <p className="text-xs text-muted-foreground mt-1.5">
                    Supports JPG, PNG, WEBP (Max 12 MB)
                  </p>
                  <input
                    type="file"
                    className="hidden"
                    accept="image/jpeg,image/png,image/webp"
                    ref={fileInputRef}
                    onChange={handleFileChange}
                    aria-label="File input"
                  />
                </div>
              ) : (
                <div className="relative rounded-xl overflow-hidden border bg-muted/40 min-h-[260px] flex items-center justify-center">
                  <img
                    src={previewUrl}
                    alt="Selected crop leaf for analysis"
                    className="w-full h-auto max-h-[360px] object-contain"
                  />
                  <button
                    type="button"
                    onClick={clearSelection}
                    className="absolute top-2 right-2 bg-black/60 hover:bg-black/80 text-white rounded-full p-2 transition-colors"
                    aria-label="Remove image"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              )}

              <div className="flex gap-2.5">
                {!previewUrl ? (
                  <Button
                    type="button"
                    onClick={handleTakePhoto}
                    variant="secondary"
                    className="flex-1 h-11"
                    aria-label="Take photo with camera"
                  >
                    <Camera className="mr-2 h-4 w-4" /> Take Photo
                  </Button>
                ) : (
                  <>
                    <Button
                      type="button"
                      onClick={clearSelection}
                      variant="outline"
                      className="h-11"
                      disabled={isAnalyzing}
                    >
                      <RotateCcw className="mr-2 h-4 w-4" /> Retake
                    </Button>
                    <Button
                      type="button"
                      onClick={handleAnalyze}
                      disabled={isAnalyzing}
                      className="flex-1 h-11 font-semibold"
                    >
                      {isAnalyzing ? (
                        <><RefreshCw className="mr-2 h-4 w-4 animate-spin" /> Analyzing...</>
                      ) : isProduce ? (
                        <><Apple className="mr-2 h-4 w-4" /> Analyze Produce</>
                      ) : (
                        <><Leaf className="mr-2 h-4 w-4" /> Analyze Image</>
                      )}
                    </Button>
                  </>
                )}
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Right: Results */}
        <div className="lg:col-span-7">
          <Card className="shadow-sm border-primary/15 h-full">
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2">
                <Microscope className="h-5 w-5 text-primary" />
                {isProduce ? 'Produce Condition & Handling Guide' : 'Prediction & Disease Information'}
              </CardTitle>
            </CardHeader>
            <CardContent>
              {error && (
                <div
                  className="p-4 rounded-xl border bg-destructive/10 text-destructive border-destructive/30 flex gap-3"
                  role="alert"
                >
                  <AlertTriangle className="h-5 w-5 flex-shrink-0 mt-0.5" />
                  <div>
                    <h3 className="font-semibold text-sm">Analysis Error</h3>
                    <p className="text-sm mt-1">{error}</p>
                  </div>
                </div>
              )}

              {isAnalyzing && !error && (
                <div className="flex flex-col items-center justify-center py-16 text-center space-y-4">
                  <RefreshCw className="h-10 w-10 animate-spin text-primary" />
                  <div>
                    <p className="text-foreground font-medium" aria-live="polite">
                      Validating quality &amp; identifying crop disease...
                    </p>
                    <p className="text-xs text-muted-foreground mt-1">
                      Checking sharpness, crop class &amp; confidence gates
                    </p>
                  </div>
                </div>
              )}

              {!isAnalyzing && !analysis && !error && (
                <div className="flex flex-col items-center justify-center py-16 text-center space-y-3 border border-dashed rounded-xl bg-muted/20">
                  <ImageIcon className="h-12 w-12 text-muted-foreground/40" />
                  <p className="text-sm font-medium text-foreground">No prediction yet</p>
                  <p className="text-xs text-muted-foreground max-w-sm">
                    {isProduce
                      ? 'Upload or capture a fruit or vegetable photo and click Analyze Produce to identify the produce item and Healthy vs Rotten status.'
                      : 'Upload or capture a leaf photo and click Analyze Image to view crop detection, confidence score, symptoms, and management recommendations.'}
                  </p>
                </div>
              )}

              {analysis && <DiseaseResultCard analysis={analysis} />}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
};

export default PlantDiseaseDetection;
