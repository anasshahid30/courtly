import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addDeliveryAudioFrame,
  analyzeRecognizedSpeech,
  buildDeliveryPracticeAssessment,
  buildVocalDeliverySummary,
  createDeliveryAggregate,
  createDeliveryRecording,
  finishDeliveryRecording,
  isEligibleAudioObservation,
  isEligibleDeliveryObservation,
  measureAudioFrame,
  parseDeliveryAggregate,
  removeDeliveryRecording,
  sanitizeDeliveryTargets,
  setRecognizedSpeech,
  upsertDeliveryRecording,
} from '../delivery-analysis.mjs';

test('measures relative RMS and peak from real time-domain samples', () => {
  const result = measureAudioFrame(new Float32Array([0, 0.5, -0.5, 0]));
  assert.equal(result.rms, 0.3535533905932738);
  assert.equal(result.peak, 0.5);
  assert.equal(result.clipped, false);
  assert.equal(measureAudioFrame(new Uint8Array([0, 128, 255])).clipped, true);
  assert.equal(measureAudioFrame([]), null);
});

test('uses only microphone active intervals and bounds sample gaps', () => {
  let recording = createDeliveryRecording('r1');
  recording = addDeliveryAudioFrame(recording, { rms: 0.2, peak: 0.4, timestampMs: 1000, activeDurationMs: 1000 });
  recording = addDeliveryAudioFrame(recording, { rms: 0.2, peak: 0.4, timestampMs: 1100, activeDurationMs: 1100 });
  recording = addDeliveryAudioFrame(recording, { rms: 0.2, peak: 0.4, timestampMs: 110_000, activeDurationMs: 1100, eligible: false });
  recording = addDeliveryAudioFrame(recording, { rms: 0.2, peak: 0.4, timestampMs: 110_100, activeDurationMs: 1200 });
  assert.equal(recording.activeDurationMs, 1200);
  assert.equal(recording.audioObservationCount, 3);
  assert.equal(recording.audioObservedMilliseconds, 300);
  assert.equal(recording.voicedMilliseconds, 300);
});

test('counts meaningful pauses from voice activity and records actual clipping', () => {
  let recording = createDeliveryRecording('r2');
  const samples = [0.08, 0.08, 0.001, 0.001, 0.001, 0.001, 0.001, 0.001, 0.08];
  samples.forEach((rms, index) => {
    recording = addDeliveryAudioFrame(recording, {
      rms, peak: index === 8 ? 0.99 : rms, timestampMs: index * 100, activeDurationMs: index * 100,
    });
  });
  recording = finishDeliveryRecording(recording, { activeDurationMs: 700, recognizedWordCount: 5 });
  assert.equal(recording.pauseCount, 1);
  assert.ok(recording.longestPauseMs >= 500);
  assert.equal(recording.clippingSampleCount, 1);
});

test('replaces cumulative Whisper revision counts and analyses fillers and direct repetitions', () => {
  const stats = analyzeRecognizedSpeech('Um, the the agreed record. The agreed record supports our request.');
  assert.equal(stats.wordCount, 11);
  assert.equal(stats.fillerWordCount, 1);
  assert.equal(stats.repeatedWordCount, 1);
  assert.ok(stats.repeatedPhraseCount >= 1);

  let recording = createDeliveryRecording('r3');
  recording = setRecognizedSpeech(recording, 'Um, the claim is late.');
  recording = setRecognizedSpeech(recording, 'The claim is late and delivery was delayed.');
  assert.equal(recording.recognizedWordCount, 8);
  assert.equal(recording.fillerWordCount, 0);
});

test('summary uses active duration and withholds pace when evidence is insufficient', () => {
  let aggregate = createDeliveryAggregate('session-a');
  let short = createDeliveryRecording('short');
  short = finishDeliveryRecording(short, { activeDurationMs: 3000, recognizedWordCount: 8 });
  aggregate = upsertDeliveryRecording(aggregate, short);
  const insufficient = buildVocalDeliverySummary(aggregate);
  assert.equal(insufficient.speakingPaceWpm, null);
  assert.equal(insufficient.available, false);

  let long = createDeliveryRecording('long');
  for (let i = 0; i < 80; i += 1) {
    long = addDeliveryAudioFrame(long, {
      rms: i % 3 === 0 ? 0.001 : 0.04,
      peak: i === 20 ? 0.99 : 0.08,
      timestampMs: i * 100,
      activeDurationMs: i * 100,
    });
  }
  long = finishDeliveryRecording(long, { activeDurationMs: 8000, recognizedWordCount: 24, fillerWordCount: 2 });
  aggregate = upsertDeliveryRecording(aggregate, long);
  const summary = buildVocalDeliverySummary(aggregate);
  assert.equal(summary.speakingPaceWpm, 174.5);
  assert.ok(summary.articulationRateWpm > 180);
  assert.equal(summary.recognizedWordCount, 32);
  assert.equal(summary.fillerWordCount, 2);
  assert.equal(summary.audioObservationCoveragePercent, 72.7);
  assert.equal(summary.clippingPercent, 1.3);
  assert.equal(summary.activeRecordingDurationSeconds, 11);
});

test('stores aggregate measurements only and rejects another session aggregate', () => {
  let aggregate = createDeliveryAggregate('session-a');
  const recording = finishDeliveryRecording(setRecognizedSpeech(createDeliveryRecording('r'), 'spoken words'), {
    activeDurationMs: 5000,
    recognizedWordCount: 2,
  });
  aggregate = upsertDeliveryRecording(aggregate, recording);
  const raw = JSON.stringify(aggregate);
  assert.doesNotMatch(raw, /spoken words/);
  assert.deepEqual(parseDeliveryAggregate(raw, 'session-b').recordings, []);
  assert.equal(parseDeliveryAggregate(raw, 'session-a').recordings[0].recognizedWordCount, 2);
  assert.equal(removeDeliveryRecording(aggregate, 'r').recordings.length, 0);
});

test('keeps microphone observations associated with the hearing stage at recording start', () => {
  const recording = createDeliveryRecording('r-stage', 3);
  const saved = parseDeliveryAggregate(JSON.stringify(upsertDeliveryRecording(createDeliveryAggregate('session-a'), recording)), 'session-a');
  assert.equal(saved.recordings[0].stageAtStart, 3);
  assert.equal(createDeliveryRecording('r-invalid-stage', 8).stageAtStart, null);
});

test('practice attainment uses only measured user targets and needs two measures', () => {
  const targets = { faceFramingMinPercent: 85, paceMinWpm: 120, paceMaxWpm: 170 };
  const oneMeasure = buildDeliveryPracticeAssessment(
    { deliveryCameraFramingPercent: 90 },
    { speakingPaceWpm: null },
    targets,
  );
  assert.equal(oneMeasure.percent, null);
  const twoMeasures = buildDeliveryPracticeAssessment(
    { deliveryCameraFramingPercent: 90 },
    { speakingPaceWpm: 150 },
    targets,
  );
  assert.equal(twoMeasures.percent, 100);
  assert.equal(twoMeasures.measuredTargets, 2);
  const failed = buildDeliveryPracticeAssessment(
    { deliveryCameraFramingPercent: 50 },
    { speakingPaceWpm: 200 },
    targets,
  );
  assert.equal(failed.percent, 0);
});

test('practice pace targets stay ordered when the minimum is raised alone', () => {
  const targets = sanitizeDeliveryTargets({ paceMinWpm: 240 });
  assert.equal(targets.paceMinWpm, 240);
  assert.equal(targets.paceMaxWpm, 240);
});

test('camera observations are eligible only while visible student speech is active', () => {
  assert.equal(isEligibleDeliveryObservation({ pageVisible: true, micActive: true, paused: false, voiceActive: true, aiSpeechActive: false }), true);
  assert.equal(isEligibleDeliveryObservation({ pageVisible: false, micActive: true, paused: false, voiceActive: true, aiSpeechActive: false }), false);
  assert.equal(isEligibleDeliveryObservation({ pageVisible: true, micActive: true, paused: true, voiceActive: true, aiSpeechActive: false }), false);
  assert.equal(isEligibleDeliveryObservation({ pageVisible: true, micActive: true, paused: false, voiceActive: true, aiSpeechActive: true }), false);
  assert.equal(isEligibleDeliveryObservation({ pageVisible: true, micActive: true, paused: false, voiceActive: false, aiSpeechActive: false }), false);
});

test('audio analysis accepts silence inside an eligible interval and excludes hidden, paused, and AI speech', () => {
  assert.equal(isEligibleAudioObservation({ pageVisible: true, micActive: true, paused: false, aiSpeechActive: false }), true);
  assert.equal(isEligibleAudioObservation({ pageVisible: false, micActive: true, paused: false, aiSpeechActive: false }), false);
  assert.equal(isEligibleAudioObservation({ pageVisible: true, micActive: true, paused: true, aiSpeechActive: false }), false);
  assert.equal(isEligibleAudioObservation({ pageVisible: true, micActive: true, paused: false, aiSpeechActive: true }), false);

  let recording = createDeliveryRecording('pause-test');
  const samples = [0.05, 0.04, 0.001, 0.001, 0.001, 0.001, 0.001, 0.001, 0.05];
  samples.forEach((rms, index) => {
    recording = addDeliveryAudioFrame(recording, { rms, peak: rms, timestampMs: index * 100, activeDurationMs: index * 100, eligible: true });
  });
  assert.equal(recording.pauseCount, 1);
  assert.equal(recording.longestPauseMs, 600);
  assert.equal(recording.voicedMilliseconds, 300);
});
