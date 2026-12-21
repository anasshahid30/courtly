export const ONBOARDING_RECORDING_LIMIT_MS = 15_000;
export const ONBOARDING_MIN_AUDIO_BYTES = 256;
export const ONBOARDING_MIN_INPUT_LEVEL = 1.5;

export const ONBOARDING_AUDIO_STATUSES = Object.freeze({
  NOT_TESTED: 'not-tested',
  REQUESTING_PERMISSION: 'requesting-permission',
  RECORDING: 'recording',
  PROCESSING: 'processing',
  VERIFIED: 'verified',
  PERMISSION_DENIED: 'permission-denied',
  NO_DEVICE: 'no-device',
  NO_SPEECH: 'no-speech',
  TRANSCRIPTION_UNAVAILABLE: 'transcription-unavailable',
  FAILED: 'failed',
});

export function buildMicrophoneConstraints(deviceId = '') {
  const audio = {
    echoCancellation: true,
    noiseSuppression: true,
    autoGainControl: true,
  };
  if (deviceId) audio.deviceId = { exact: deviceId };
  return { audio, video: false };
}

export function combineCalibrationAudio(chunks, mimeType = 'audio/webm') {
  const nonEmptyChunks = (chunks ?? []).filter((chunk) => chunk && chunk.size > 0);
  return nonEmptyChunks.length ? new Blob(nonEmptyChunks, { type: mimeType }) : null;
}

export function hasVerifiedMicrophoneCapture(blob, peakInputLevel) {
  return Boolean(
    blob && blob.size >= ONBOARDING_MIN_AUDIO_BYTES &&
    Number.isFinite(peakInputLevel) && peakInputLevel >= ONBOARDING_MIN_INPUT_LEVEL,
  );
}

export function microphonePermissionStatus(error) {
  const name = String(error?.name ?? '');
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError' || name === 'SecurityError') {
    return ONBOARDING_AUDIO_STATUSES.PERMISSION_DENIED;
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError' || name === 'OverconstrainedError') {
    return ONBOARDING_AUDIO_STATUSES.NO_DEVICE;
  }
  return ONBOARDING_AUDIO_STATUSES.FAILED;
}
