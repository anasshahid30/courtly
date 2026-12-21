export const DELIVERY_RECORDING_LIMIT = 100;
export const MIN_DELIVERY_DURATION_MS = 5_000;
export const MIN_DELIVERY_SAMPLES = 15;
export const MIN_PACE_WORDS = 5;
export const MIN_MEANINGFUL_PAUSE_MS = 500;
export const LOW_INPUT_RMS_REFERENCE = 0.015;
export const CLIPPING_PEAK_REFERENCE = 0.98;
const MIN_VOICE_RMS = 0.012;
const MAX_SAMPLE_INTERVAL_MS = 250;

const safeNumber = (value, fallback = 0) => Number.isFinite(value) && value >= 0 ? value : fallback;
const wordMatches = (value) => String(value ?? '').match(/[\p{L}\p{N}]+(?:['’][\p{L}\p{N}]+)*/gu) ?? [];

export function createDeliveryAggregate(sessionId) {
  return { version: 1, sessionId: String(sessionId), recordings: [] };
}

export function createDeliveryRecording(recordingId, stageAtStart = null) {
  return {
    recordingId: String(recordingId),
    stageAtStart: Number.isInteger(stageAtStart) && stageAtStart >= 0 && stageAtStart <= 5 ? stageAtStart : null,
    activeDurationMs: 0,
    recognizedWordCount: 0,
    fillerWordCount: 0,
    repeatedWordCount: 0,
    repeatedPhraseCount: 0,
    voicedMilliseconds: 0,
    pauseCount: 0,
    longestPauseMs: 0,
    audioObservedMilliseconds: 0,
    audioObservationCount: 0,
    lowInputSampleCount: 0,
    clippingSampleCount: 0,
    rmsSum: 0,
    rmsSquaredSum: 0,
    noiseFloorRms: 0.005,
    lastSampleAtMs: null,
    currentSilenceMs: 0,
    hasVoice: false,
    complete: false,
    submittedFromUneditedSpeech: false,
  };
}

function sanitizeRecording(value) {
  if (!value || typeof value !== 'object' || typeof value.recordingId !== 'string' || !value.recordingId) return null;
  const recording = createDeliveryRecording(value.recordingId);
  for (const key of Object.keys(recording)) {
    if (key === 'recordingId' || key === 'stageAtStart' || key === 'lastSampleAtMs' || key === 'hasVoice' || key === 'complete' || key === 'submittedFromUneditedSpeech') continue;
    recording[key] = safeNumber(value[key]);
  }
  recording.lastSampleAtMs = null;
  recording.stageAtStart = Number.isInteger(value.stageAtStart) && value.stageAtStart >= 0 && value.stageAtStart <= 5 ? value.stageAtStart : null;
  recording.hasVoice = value.hasVoice === true;
  recording.complete = value.complete === true;
  recording.submittedFromUneditedSpeech = value.submittedFromUneditedSpeech === true;
  recording.noiseFloorRms = Math.min(0.05, Math.max(0.001, safeNumber(value.noiseFloorRms, 0.005)));
  return recording;
}

export function parseDeliveryAggregate(raw, expectedSessionId) {
  const empty = createDeliveryAggregate(expectedSessionId);
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || parsed.version !== 1 || String(parsed.sessionId) !== String(expectedSessionId) || !Array.isArray(parsed.recordings)) return empty;
    const recordings = parsed.recordings.map(sanitizeRecording).filter(Boolean).slice(-DELIVERY_RECORDING_LIMIT);
    return { ...empty, recordings };
  } catch {
    return empty;
  }
}

export function upsertDeliveryRecording(aggregate, recording) {
  const clean = sanitizeRecording(recording);
  if (!clean) return aggregate;
  const recordings = aggregate.recordings.filter((item) => item.recordingId !== clean.recordingId);
  recordings.push(clean);
  recordings.sort((a, b) => a.recordingId.localeCompare(b.recordingId));
  return { ...aggregate, recordings: recordings.slice(-DELIVERY_RECORDING_LIMIT) };
}

export function removeDeliveryRecording(aggregate, recordingId) {
  return { ...aggregate, recordings: aggregate.recordings.filter((item) => item.recordingId !== String(recordingId)) };
}

export function measureAudioFrame(samples) {
  if (!samples || !Number.isFinite(samples.length) || samples.length === 0) return null;
  let sumSquares = 0;
  let peak = 0;
  const byteData = samples instanceof Uint8Array;
  for (const sample of samples) {
    const normalized = byteData ? (sample - 128) / 128 : Number(sample);
    if (!Number.isFinite(normalized)) return null;
    const amplitude = Math.min(1, Math.max(-1, normalized));
    const absolute = Math.abs(amplitude);
    sumSquares += amplitude * amplitude;
    peak = Math.max(peak, absolute);
  }
  return { rms: Math.sqrt(sumSquares / samples.length), peak, clipped: peak >= CLIPPING_PEAK_REFERENCE };
}

export function isEligibleDeliveryObservation({ pageVisible, micActive, paused, voiceActive, aiSpeechActive }) {
  return pageVisible === true && micActive === true && paused !== true && voiceActive === true && aiSpeechActive !== true;
}

export function isEligibleAudioObservation({ pageVisible, micActive, paused, aiSpeechActive }) {
  return pageVisible === true && micActive === true && paused !== true && aiSpeechActive !== true;
}

export function breakDeliveryAudioInterval(recording) {
  return { ...recording, lastSampleAtMs: null, currentSilenceMs: 0 };
}

export function addDeliveryAudioFrame(recording, { rms, peak, timestampMs, activeDurationMs, eligible = true }) {
  if (!eligible) return breakDeliveryAudioInterval(recording);
  if (![rms, peak, timestampMs, activeDurationMs].every(Number.isFinite) || rms < 0 || peak < 0) return recording;
  const elapsed = recording.lastSampleAtMs === null
    ? 100
    : Math.min(MAX_SAMPLE_INTERVAL_MS, Math.max(0, timestampMs - recording.lastSampleAtMs));
  const threshold = Math.max(MIN_VOICE_RMS, recording.noiseFloorRms * 2.5);
  const voiced = rms >= threshold;
  let pauseCount = recording.pauseCount;
  let longestPauseMs = recording.longestPauseMs;
  let currentSilenceMs = recording.currentSilenceMs;
  let voicedMilliseconds = recording.voicedMilliseconds;
  if (voiced) {
    if (recording.hasVoice && currentSilenceMs >= MIN_MEANINGFUL_PAUSE_MS) {
      pauseCount += 1;
      longestPauseMs = Math.max(longestPauseMs, currentSilenceMs);
    }
    currentSilenceMs = 0;
    voicedMilliseconds += elapsed;
  } else if (recording.hasVoice) {
    currentSilenceMs += elapsed;
  }
  const noiseFloorRms = !voiced
    ? Math.min(0.05, Math.max(0.001, recording.noiseFloorRms * 0.92 + rms * 0.08))
    : recording.noiseFloorRms;
  return {
    ...recording,
    activeDurationMs: Math.max(recording.activeDurationMs, activeDurationMs),
    voicedMilliseconds,
    pauseCount,
    longestPauseMs,
    currentSilenceMs,
    hasVoice: recording.hasVoice || voiced,
    noiseFloorRms,
    lastSampleAtMs: timestampMs,
    audioObservedMilliseconds: recording.audioObservedMilliseconds + elapsed,
    audioObservationCount: recording.audioObservationCount + 1,
    lowInputSampleCount: recording.lowInputSampleCount + (rms < LOW_INPUT_RMS_REFERENCE ? 1 : 0),
    clippingSampleCount: recording.clippingSampleCount + (peak >= CLIPPING_PEAK_REFERENCE ? 1 : 0),
    rmsSum: recording.rmsSum + rms,
    rmsSquaredSum: recording.rmsSquaredSum + rms * rms,
  };
}

export function analyzeRecognizedSpeech(text) {
  const words = wordMatches(text).map((word) => word.toLocaleLowerCase());
  const fillerWordCount = words.filter((word) => word === 'um' || word === 'uh' || word === 'erm').length;
  let repeatedWordCount = 0;
  for (let index = 1; index < words.length; index += 1) {
    if (words[index] === words[index - 1]) repeatedWordCount += 1;
  }
  let repeatedPhraseCount = 0;
  for (let index = 0; index < words.length;) {
    let repeated = false;
    for (let length = Math.min(5, Math.floor((words.length - index) / 2)); length >= 2; length -= 1) {
      if (words.slice(index, index + length).every((word, offset) => word === words[index + length + offset])) {
        repeatedPhraseCount += 1;
        index += length * 2;
        repeated = true;
        break;
      }
    }
    if (!repeated) index += 1;
  }
  return { wordCount: words.length, fillerWordCount, repeatedWordCount, repeatedPhraseCount };
}

export function setRecognizedSpeech(recording, text) {
  const stats = analyzeRecognizedSpeech(text);
  return {
    ...recording,
    recognizedWordCount: stats.wordCount,
    fillerWordCount: stats.fillerWordCount,
    repeatedWordCount: stats.repeatedWordCount,
    repeatedPhraseCount: stats.repeatedPhraseCount,
  };
}

export function finishDeliveryRecording(recording, { activeDurationMs, recognizedWordCount, fillerWordCount, repeatedWordCount, repeatedPhraseCount }) {
  const trailingPause = recording.hasVoice && recording.currentSilenceMs >= MIN_MEANINGFUL_PAUSE_MS;
  return {
    ...recording,
    activeDurationMs: Math.max(recording.activeDurationMs, safeNumber(activeDurationMs)),
    recognizedWordCount: Number.isInteger(recognizedWordCount) ? Math.max(0, recognizedWordCount) : recording.recognizedWordCount,
    fillerWordCount: Number.isInteger(fillerWordCount) ? Math.max(0, fillerWordCount) : recording.fillerWordCount,
    repeatedWordCount: Number.isInteger(repeatedWordCount) ? Math.max(0, repeatedWordCount) : recording.repeatedWordCount,
    repeatedPhraseCount: Number.isInteger(repeatedPhraseCount) ? Math.max(0, repeatedPhraseCount) : recording.repeatedPhraseCount,
    pauseCount: recording.pauseCount + (trailingPause ? 1 : 0),
    longestPauseMs: trailingPause ? Math.max(recording.longestPauseMs, recording.currentSilenceMs) : recording.longestPauseMs,
    currentSilenceMs: 0,
    complete: true,
    lastSampleAtMs: null,
  };
}

export function markDeliveryRecordingSubmitted(recording) {
  return { ...recording, submittedFromUneditedSpeech: recording.recognizedWordCount > 0 };
}

export function buildVocalDeliverySummary(aggregate) {
  const recordings = aggregate?.recordings ?? [];
  const sum = (key) => recordings.reduce((total, item) => total + safeNumber(item[key]), 0);
  const activeDurationMs = sum('activeDurationMs');
  const audioObservedMs = sum('audioObservedMilliseconds');
  const audioObservationCount = sum('audioObservationCount');
  const wordCount = sum('recognizedWordCount');
  const voicedMs = sum('voicedMilliseconds');
  const coverage = activeDurationMs > 0 ? Math.min(100, (audioObservedMs / activeDurationMs) * 100) : null;
  const reliableAudio = activeDurationMs >= MIN_DELIVERY_DURATION_MS && audioObservationCount >= MIN_DELIVERY_SAMPLES && coverage >= 50;
  const reliableSpeech = reliableAudio && wordCount >= MIN_PACE_WORDS;
  const rmsSamples = sum('rmsSum');
  const squaredSamples = sum('rmsSquaredSum');
  const averageRms = audioObservationCount ? rmsSamples / audioObservationCount : null;
  const variance = audioObservationCount && averageRms !== null ? Math.max(0, squaredSamples / audioObservationCount - averageRms * averageRms) : null;
  const round = (value, digits = 1) => value === null || !Number.isFinite(value) ? null : Number(value.toFixed(digits));
  return {
    available: reliableAudio,
    recordingCount: recordings.filter((item) => item.complete).length,
    completedSpokenSubmissions: recordings.filter((item) => item.complete && item.submittedFromUneditedSpeech).length,
    activeRecordingDurationSeconds: activeDurationMs > 0 ? round(activeDurationMs / 1000) : null,
    recognizedWordCount: wordCount,
    speakingPaceWpm: reliableSpeech ? round((wordCount * 60_000) / activeDurationMs) : null,
    articulationRateWpm: reliableSpeech && voicedMs >= MIN_DELIVERY_DURATION_MS ? round((wordCount * 60_000) / voicedMs) : null,
    estimatedVoicedDurationSeconds: reliableAudio ? round(voicedMs / 1000) : null,
    speechToSilencePercent: reliableAudio ? round(Math.min(100, (voicedMs / activeDurationMs) * 100)) : null,
    pauseCount: reliableAudio ? sum('pauseCount') : null,
    longestPauseSeconds: reliableAudio ? round(sum('longestPauseMs') / 1000) : null,
    audioObservationCoveragePercent: coverage === null ? null : round(coverage),
    lowInputPercent: reliableAudio ? round((sum('lowInputSampleCount') / audioObservationCount) * 100) : null,
    clippingPercent: reliableAudio ? round((sum('clippingSampleCount') / audioObservationCount) * 100) : null,
    averageInputRms: reliableAudio ? round(averageRms, 4) : null,
    relativeInputVariationPercent: reliableAudio && averageRms > 0 ? round((Math.sqrt(variance) / averageRms) * 100) : null,
    fillerWordCount: reliableSpeech ? sum('fillerWordCount') : null,
    repeatedWordCount: reliableSpeech ? sum('repeatedWordCount') : null,
    repeatedPhraseCount: reliableSpeech ? sum('repeatedPhraseCount') : null,
  };
}

export function buildDeliveryPracticeAssessment(visionSummary, vocalSummary, targets) {
  const measuredTargets = [];
  if (Number.isFinite(visionSummary?.deliveryCameraFramingPercent)) {
    measuredTargets.push(visionSummary.deliveryCameraFramingPercent >= targets.faceFramingMinPercent);
  }
  if (Number.isFinite(vocalSummary?.speakingPaceWpm)) {
    measuredTargets.push(vocalSummary.speakingPaceWpm >= targets.paceMinWpm && vocalSummary.speakingPaceWpm <= targets.paceMaxWpm);
  }
  const available = measuredTargets.length >= 2;
  return {
    available,
    percent: available ? Math.round((measuredTargets.filter(Boolean).length / measuredTargets.length) * 100) : null,
    measuredTargets: measuredTargets.length,
    targetCount: 2,
  };
}

export function sanitizeDeliveryTargets(value) {
  const input = value && typeof value === 'object' ? value : {};
  const integer = (candidate, fallback, minimum, maximum) => Number.isFinite(Number(candidate))
    ? Math.max(minimum, Math.min(maximum, Math.round(Number(candidate))))
    : fallback;
  const paceMinWpm = integer(input.paceMinWpm, 120, 60, 250);
  const paceMaxWpm = integer(input.paceMaxWpm, Math.max(180, paceMinWpm), paceMinWpm, 300);
  return {
    faceFramingMinPercent: integer(input.faceFramingMinPercent, 80, 40, 100),
    paceMinWpm,
    paceMaxWpm,
  };
}

export function deliveryStorageKey(sessionId) {
  return `courtly.delivery.analysis.v1:${String(sessionId)}`;
}

export function deliveryTargetsStorageKey() {
  return 'courtly.delivery.targets.v1';
}
