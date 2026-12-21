export interface DeliveryRecordingAggregate {
  recordingId: string;
  stageAtStart: number | null;
  activeDurationMs: number;
  recognizedWordCount: number;
  fillerWordCount: number;
  repeatedWordCount: number;
  repeatedPhraseCount: number;
  voicedMilliseconds: number;
  pauseCount: number;
  longestPauseMs: number;
  audioObservedMilliseconds: number;
  audioObservationCount: number;
  lowInputSampleCount: number;
  clippingSampleCount: number;
  rmsSum: number;
  rmsSquaredSum: number;
  noiseFloorRms: number;
  lastSampleAtMs: number | null;
  currentSilenceMs: number;
  hasVoice: boolean;
  complete: boolean;
  submittedFromUneditedSpeech: boolean;
}

export interface DeliveryAggregate {
  version: 1;
  sessionId: string;
  recordings: DeliveryRecordingAggregate[];
}

export interface VocalDeliverySummary {
  available: boolean;
  recordingCount: number;
  completedSpokenSubmissions: number;
  activeRecordingDurationSeconds: number | null;
  recognizedWordCount: number;
  speakingPaceWpm: number | null;
  articulationRateWpm: number | null;
  estimatedVoicedDurationSeconds: number | null;
  speechToSilencePercent: number | null;
  pauseCount: number | null;
  longestPauseSeconds: number | null;
  audioObservationCoveragePercent: number | null;
  lowInputPercent: number | null;
  clippingPercent: number | null;
  averageInputRms: number | null;
  relativeInputVariationPercent: number | null;
  fillerWordCount: number | null;
  repeatedWordCount: number | null;
  repeatedPhraseCount: number | null;
}

export interface DeliveryPracticeTargets {
  faceFramingMinPercent: number;
  paceMinWpm: number;
  paceMaxWpm: number;
}

export function createDeliveryAggregate(sessionId: string | number): DeliveryAggregate;
export function createDeliveryRecording(recordingId: string, stageAtStart?: number | null): DeliveryRecordingAggregate;
export function parseDeliveryAggregate(raw: string, expectedSessionId: string | number): DeliveryAggregate;
export function upsertDeliveryRecording(aggregate: DeliveryAggregate, recording: DeliveryRecordingAggregate): DeliveryAggregate;
export function removeDeliveryRecording(aggregate: DeliveryAggregate, recordingId: string): DeliveryAggregate;
export function measureAudioFrame(samples: Uint8Array | Float32Array): { rms: number; peak: number; clipped: boolean } | null;
export function isEligibleDeliveryObservation(input: { pageVisible: boolean; micActive: boolean; paused: boolean; voiceActive: boolean; aiSpeechActive: boolean }): boolean;
export function isEligibleAudioObservation(input: { pageVisible: boolean; micActive: boolean; paused: boolean; aiSpeechActive: boolean }): boolean;
export function breakDeliveryAudioInterval(recording: DeliveryRecordingAggregate): DeliveryRecordingAggregate;
export function addDeliveryAudioFrame(recording: DeliveryRecordingAggregate, input: { rms: number; peak: number; timestampMs: number; activeDurationMs: number; eligible?: boolean }): DeliveryRecordingAggregate;
export function analyzeRecognizedSpeech(text: string): { wordCount: number; fillerWordCount: number; repeatedWordCount: number; repeatedPhraseCount: number };
export function setRecognizedSpeech(recording: DeliveryRecordingAggregate, text: string): DeliveryRecordingAggregate;
export function finishDeliveryRecording(recording: DeliveryRecordingAggregate, input: { activeDurationMs: number; recognizedWordCount?: number; fillerWordCount?: number; repeatedWordCount?: number; repeatedPhraseCount?: number }): DeliveryRecordingAggregate;
export function markDeliveryRecordingSubmitted(recording: DeliveryRecordingAggregate): DeliveryRecordingAggregate;
export function buildVocalDeliverySummary(aggregate: DeliveryAggregate): VocalDeliverySummary;
export function buildDeliveryPracticeAssessment(visionSummary: { deliveryCameraFramingPercent?: number | null } | null | undefined, vocalSummary: { speakingPaceWpm?: number | null } | null | undefined, targets: DeliveryPracticeTargets): { available: boolean; percent: number | null; measuredTargets: number; targetCount: number };
export function sanitizeDeliveryTargets(value: Partial<DeliveryPracticeTargets> | null | undefined): DeliveryPracticeTargets;
export function deliveryStorageKey(sessionId: string | number): string;
export function deliveryTargetsStorageKey(): string;

