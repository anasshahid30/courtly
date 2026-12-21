export type HeadOrientation = 'left' | 'right' | 'forward';
export interface PresentationObservation {
  faceVisible: boolean | null;
  faceDetected: boolean | null;
  faceGeometryAvailable: boolean | null;
  faceTrackingAvailable: boolean;
  poseDetected: boolean | null;
  poseVisible: boolean | null;
  poseTrackingAvailable: boolean;
  yawProxy: number | null;
  headOrientation: HeadOrientation | null;
  headMoved: boolean;
  headMovementObserved: boolean;
  approximatelyForwardFacing: boolean | null;
  mouthMovementObserved: boolean;
  mouthMoving: boolean | null;
  cameraFramed: boolean | null;
  shoulderAligned: boolean | null;
  headShoulderAligned: boolean | null;
  upright: boolean | null;
  torsoLeanRatio: number | null;
  movementStable: boolean | null;
  center: { x: number; y: number } | null;
  handCount: number;
  handVisible: boolean | null;
  handMovementCount: number;
  handMovementObserved: boolean;
  handCenters: Record<string, { x: number; y: number }>;
  handTrackingAvailable: boolean;
  diagnosticReasons: string[];
}

export interface PresentationAggregate {
  sampleCount: number;
  trackingMilliseconds: number;
  anyLandmarkCount: number;
  faceVisibleCount: number;
  poseVisibleCount: number;
  handVisibleCount: number;
  handSamples: number;
  handDetectedCount: number;
  handMovementCount: number;
  handMovementSamples: number;
  forwardFacingCount: number;
  leftFacingCount: number;
  rightFacingCount: number;
  headMovementCount: number;
  headMovementSamples: number;
  mouthMovementCount: number;
  mouthMovementSamples: number;
  headOrientationSamples: number;
  forwardFacingSamples: number;
  framedCount: number;
  framedSamples: number;
  alignedCount: number;
  alignedSamples: number;
  headShoulderAlignedCount: number;
  headShoulderSamples: number;
  uprightCount: number;
  uprightSamples: number;
  stableCount: number;
  stableSamples: number;
  deliverySampleCount: number;
  deliveryStageMask: number;
  deliveryTrackingMilliseconds: number;
  deliveryFaceVisibleCount: number;
  deliveryFaceSamples: number;
  deliveryUpperBodyVisibleCount: number;
  deliveryUpperBodySamples: number;
  deliveryFramedCount: number;
  deliveryFramedSamples: number;
  deliveryShoulderAlignedCount: number;
  deliveryShoulderSamples: number;
  deliveryHandMovementCount: number;
  deliveryHandMovementSamples: number;
  deliveryMouthMovementCount: number;
  deliveryMouthMovementSamples: number;
  lastDeliverySampleAt: number | null;
  inferenceMillisecondsTotal: number;
  inferenceMillisecondsCount: number;
  slowInferenceCount: number;
  lastSampleAt: number | null;
  previousCenter: { x: number; y: number } | null;
}

export interface PresentationSummary {
  version: 2;
  sessionId: string;
  available: boolean;
  sampleCount: number;
  trackingDurationSeconds: number;
  trackingCoveragePercent: number | null;
  faceVisibilityPercent: number | null;
  upperBodyVisibilityPercent: number | null;
  handVisibilityPercent: number | null;
  averageHandsDetected: number | null;
  handMovementPercent: number | null;
  forwardFacingPercent: number | null;
  approximateForwardFacingPercent: number | null;
  leftFacingPercent: number | null;
  rightFacingPercent: number | null;
  headMovementPercent: number | null;
  cameraFramingPercent: number | null;
  shoulderAlignmentPercent: number | null;
  headShoulderAlignmentPercent: number | null;
  uprightPosturePercent: number | null;
  movementStabilityPercent: number | null;
  observationCounts: { face: number; upperBody: number; hands: number; orientation: number };
  deliveryAvailable: boolean;
  deliverySampleCount: number;
  deliveryObservedStages: number[];
  deliveryDurationSeconds: number;
  deliveryFaceVisibilityPercent: number | null;
  deliveryUpperBodyVisibilityPercent: number | null;
  deliveryCameraFramingPercent: number | null;
  deliveryShoulderAlignmentPercent: number | null;
  deliveryHandMovementPercent: number | null;
  deliveryMouthMovementPercent: number | null;
  mouthMovementPercent: number | null;
  averageInferenceMilliseconds: number | null;
  slowInferencePercent: number | null;
  suggestions: string[];
}

export function derivePresentationObservation(
  faceLandmarks: Array<{ x: number; y: number; z?: number }> | undefined,
  poseLandmarks: Array<{ x: number; y: number; z?: number; visibility?: number; presence?: number }> | undefined,
  previousCenter?: { x: number; y: number } | null,
  previousYawProxy?: number | null,
  previousHandCenters?: Record<string, { x: number; y: number }>,
  handLandmarks?: Array<Array<{ x: number; y: number; z?: number; visibility?: number; presence?: number }>>,
  handedness?: string[],
  handTrackingAvailable?: boolean,
  faceTrackingAvailable?: boolean,
  poseTrackingAvailable?: boolean,
  faceBlendshapes?: Array<{ categoryName?: string; score?: number }>,
  faceDetectorPresent?: boolean,
  poseDetectorPresent?: boolean,
): PresentationObservation;
export function smoothPresentationObservation(observations: PresentationObservation[], next: PresentationObservation, windowSize?: number): {
  window: PresentationObservation[];
  faceVisible: boolean | null;
  poseVisible: boolean | null;
  approximatelyForwardFacing: boolean | null;
  cameraFramed: boolean | null;
  shoulderAligned: boolean | null;
  headShoulderAligned: boolean | null;
  upright: boolean | null;
  movementStable: boolean | null;
  handVisible: boolean | null;
  faceDetected: boolean | null;
  faceGeometryAvailable: boolean | null;
  poseDetected: boolean | null;
  handMovementObserved: boolean;
  handMovementCount: number;
  observedAt?: number;
};
export function createPresentationAggregate(): PresentationAggregate;
export function parsePresentationAggregate(raw: string): PresentationAggregate;
export function addPresentationSample(aggregate: PresentationAggregate, observation: PresentationObservation, timestampMs: number, deliveryActive?: boolean, inferenceMilliseconds?: number | null, stage?: number | null): PresentationAggregate;
export function buildPresentationSummary(aggregate: PresentationAggregate, sessionId: string | number): PresentationSummary;
export function presentationStorageKey(sessionId: string | number): string;
