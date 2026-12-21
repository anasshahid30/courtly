export function createCameraStartGate(): { acquire(): boolean; release(): void };
export function isVideoFrameEligible(
  video: Pick<HTMLVideoElement, 'readyState' | 'videoWidth' | 'videoHeight' | 'currentTime'> | null,
  now: number,
  lastAnalysisAt: number,
  lastVideoTime: number,
  intervalMs: number,
): boolean;
export function isInferenceFresh(lastSuccessAt: number, now: number, maximumAgeMs?: number): boolean;
export function getCoverTransform(
  sourceWidth: number,
  sourceHeight: number,
  targetWidth: number,
  targetHeight: number,
): { scale: number; offsetX: number; offsetY: number } | null;
export function mapLandmarkToCover(
  point: { x: number; y: number } | null | undefined,
  transform: { scale: number; offsetX: number; offsetY: number } | null,
  sourceWidth: number,
  sourceHeight: number,
): { x: number; y: number } | null;
export function isLandmarkVisible(
  point: { x: number; y: number; visibility?: number; presence?: number } | null | undefined,
  threshold?: number,
): boolean;
export function selectAlignedFaceLandmarks(
  faceCandidates: Array<Array<{ x: number; y: number; visibility?: number; presence?: number }>> | undefined,
  poseLandmarks: Array<{ x: number; y: number; visibility?: number; presence?: number }> | undefined,
  maximumDistance?: number,
): Array<{ x: number; y: number; visibility?: number; presence?: number }> | undefined;
export function summarizeTrackingAvailability(input: {
  cameraEnabled: boolean;
  sampleCount: number;
  faceSamples: number;
  poseSamples: number;
  handSamples: number;
}): 'camera-disabled' | 'insufficient-evidence' | 'observed' | 'not-available';
