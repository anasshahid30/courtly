const PREFERRED_AUDIO_TYPES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/mp4',
];

export function selectAudioRecordingMimeType(MediaRecorderConstructor) {
  if (!MediaRecorderConstructor || typeof MediaRecorderConstructor.isTypeSupported !== 'function') return '';
  return PREFERRED_AUDIO_TYPES.find((type) => MediaRecorderConstructor.isTypeSupported(type)) || '';
}

export function supportsAudioRecording(scope = globalThis) {
  return Boolean(scope?.MediaRecorder && scope?.navigator?.mediaDevices?.getUserMedia);
}
