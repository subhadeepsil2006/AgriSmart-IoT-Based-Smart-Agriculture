/**
 * cameraService.ts
 * Reusable service for native Android camera access via Capacitor.
 * The Android app NEVER depends on ESP32-CAM — this is the phone's own camera.
 */
import { Camera, CameraResultType, CameraSource } from '@capacitor/camera';
import { Capacitor } from '@capacitor/core';

export interface CapturedImage {
  /** Base64-encoded image string with data URI prefix (data:image/jpeg;base64,...) */
  dataUrl: string;
  /** Raw base64 string without prefix — used for Cloudinary upload */
  base64: string;
  format: string;
}

export type CameraError =
  | 'PERMISSION_DENIED'
  | 'CAMERA_UNAVAILABLE'
  | 'USER_CANCELLED'
  | 'INVALID_IMAGE'
  | 'UNKNOWN';

export interface CameraResult {
  success: boolean;
  image?: CapturedImage;
  error?: CameraError;
  errorMessage?: string;
}

/**
 * Check and request camera permission on Android.
 * Returns true if permission is granted.
 */
export const requestCameraPermission = async (): Promise<boolean> => {
  try {
    if (!Capacitor.isNativePlatform()) {
      // In browser (dev mode), permissions are not needed
      return true;
    }

    const status = await Camera.checkPermissions();

    if (status.camera === 'granted') {
      return true;
    }

    if (status.camera === 'denied') {
      // Permission was previously denied — user must go to Settings
      return false;
    }

    // Request permission
    const requested = await Camera.requestPermissions({ permissions: ['camera'] });
    return requested.camera === 'granted';
  } catch {
    return false;
  }
};

/**
 * Open the native Android camera, capture a photo, and return it as base64.
 * In browser (dev mode), falls back to file picker.
 */
export const captureImage = async (): Promise<CameraResult> => {
  try {
    // ── Check permission first ────────────────────────────────────────────────
    const hasPermission = await requestCameraPermission();
    if (!hasPermission) {
      return {
        success: false,
        error: 'PERMISSION_DENIED',
        errorMessage:
          'Camera permission is required. Please enable it in your device Settings.',
      };
    }

    // ── Launch native camera ──────────────────────────────────────────────────
    const photo = await Camera.getPhoto({
      quality: 85,
      width: 1024,
      height: 1024,
      allowEditing: false,
      resultType: CameraResultType.Base64,
      source: CameraSource.Camera, // Always uses native camera, NOT gallery
      saveToGallery: false,
      correctOrientation: true,
      presentationStyle: 'fullscreen',
    });

    if (!photo.base64String) {
      return {
        success: false,
        error: 'INVALID_IMAGE',
        errorMessage: 'No image data was returned from the camera.',
      };
    }

    const format = photo.format || 'jpeg';
    const rawDataUrl = `data:image/${format};base64,${photo.base64String}`;
    const normalized = await normalizeImageForInference(rawDataUrl, 1024, 0.86);

    return {
      success: true,
      image: {
        dataUrl: normalized.dataUrl,
        base64: normalized.base64,
        format: 'jpeg',
      },
    };
  } catch (err: any) {
    const message = err?.message || String(err);

    if (message.toLowerCase().includes('cancel') || message.toLowerCase().includes('dismissed')) {
      return { success: false, error: 'USER_CANCELLED', errorMessage: 'Camera was closed.' };
    }

    if (message.toLowerCase().includes('permission') || message.toLowerCase().includes('denied')) {
      return {
        success: false,
        error: 'PERMISSION_DENIED',
        errorMessage: 'Camera permission denied. Enable it in device Settings.',
      };
    }

    if (message.toLowerCase().includes('not available') || message.toLowerCase().includes('unavailable')) {
      return {
        success: false,
        error: 'CAMERA_UNAVAILABLE',
        errorMessage: 'Camera is not available on this device.',
      };
    }

    return {
      success: false,
      error: 'UNKNOWN',
      errorMessage: `Camera error: ${message}`,
    };
  }
};

export interface NormalizedImage {
  blob: Blob;
  base64: string;
  dataUrl: string;
}

function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(reader.error || new Error('Failed to read image blob'));
    reader.readAsDataURL(blob);
  });
}

/**
 * Downscales oversized smartphone camera / gallery images (up to 1024 px max edge)
 * before AI inference or backend upload so neither the phone WebView nor Render AI
 * allocates giant full-resolution bitmaps.
 */
export async function normalizeImageForInference(
  input: Blob | string,
  maxSide = 1024,
  quality = 0.86
): Promise<NormalizedImage> {
  const srcBlob =
    typeof input === 'string'
      ? await (await fetch(input.startsWith('data:') ? input : `data:image/jpeg;base64,${input}`)).blob()
      : input;

  const objectUrl = URL.createObjectURL(srcBlob);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error('Failed to decode image for normalization'));
      el.src = objectUrl;
    });

    const w = img.naturalWidth || img.width;
    const h = img.naturalHeight || img.height;
    if (w > 0 && h > 0 && (Math.max(w, h) > maxSide || srcBlob.size > 1_200_000)) {
      const scale = Math.min(1, maxSide / Math.max(w, h));
      const tw = Math.max(1, Math.round(w * scale));
      const th = Math.max(1, Math.round(h * scale));
      const canvas = document.createElement('canvas');
      canvas.width = tw;
      canvas.height = th;
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.drawImage(img, 0, 0, tw, th);
        const outBlob = await new Promise<Blob | null>((resolve) =>
          canvas.toBlob(resolve, 'image/jpeg', quality)
        );
        if (outBlob) {
          const dataUrl = await blobToDataUrl(outBlob);
          const base64 = dataUrl.split(',')[1] || '';
          return { blob: outBlob, base64, dataUrl };
        }
      }
    }

    const dataUrl =
      typeof input === 'string' && input.startsWith('data:') ? input : await blobToDataUrl(srcBlob);
    const base64 = dataUrl.split(',')[1] || '';
    return { blob: srcBlob, base64, dataUrl };
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}
