export const ONBOARDING_RECORDING_LIMIT_MS: number;
export const ONBOARDING_MIN_AUDIO_BYTES: number;
export const ONBOARDING_MIN_INPUT_LEVEL: number;
export const ONBOARDING_AUDIO_STATUSES: Readonly<{
  NOT_TESTED: 'not-tested';
  REQUESTING_PERMISSION: 'requesting-permission';
  RECORDING: 'recording';
  PROCESSING: 'processing';
  VERIFIED: 'verified';
  PERMISSION_DENIED: 'permission-denied';
  NO_DEVICE: 'no-device';
  NO_SPEECH: 'no-speech';
  TRANSCRIPTION_UNAVAILABLE: 'transcription-unavailable';
  FAILED: 'failed';
}>;
export function buildMicrophoneConstraints(deviceId?: string): MediaStreamConstraints;
export function combineCalibrationAudio(chunks: BlobPart[], mimeType?: string): Blob | null;
export function hasVerifiedMicrophoneCapture(blob: Blob | null, peakInputLevel: number): boolean;
export function microphonePermissionStatus(error: unknown): string;
