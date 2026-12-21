import test from 'node:test';
import assert from 'node:assert/strict';
import {
  AUDIO_SEGMENT_DURATION_MS, TRANSCRIPTION_SNAPSHOT_INTERVAL_MS, MAX_CONTINUOUS_RECORDING_MS,
  combineRecorderChunks, mergeTranscriptSegments, applyProgressiveTranscript,
  isExpectedNoSpeechError, shouldTakeTranscriptionSnapshot,
} from '../continuous-speech.mjs';

test('recording is split below backend duration and bytes limits with periodic snapshots', () => {
  assert.equal(AUDIO_SEGMENT_DURATION_MS, 30_000);
  assert.equal(TRANSCRIPTION_SNAPSHOT_INTERVAL_MS, 10_000);
  assert.equal(MAX_CONTINUOUS_RECORDING_MS, 600_000);
  assert.equal(shouldTakeTranscriptionSnapshot(10_000, 0), true);
  assert.equal(shouldTakeTranscriptionSnapshot(9_500, 0), false);
});

test('chunk assembly preserves all ordered recorder data and media type', async () => {
  const blob = combineRecorderChunks([new Blob(['first']), new Blob(['second'])], 'audio/webm');
  assert.equal(blob.type, 'audio/webm');
  assert.equal(await blob.text(), 'firstsecond');
  assert.equal(combineRecorderChunks([]), null);
});

test('latest segment revisions replace interim text and adjacent segments deduplicate overlap', () => {
  assert.equal(mergeTranscriptSegments([
    { segmentIndex: 1, revision: 1, text: 'I appear today, Counsel' },
    { segmentIndex: 0, revision: 1, text: 'May it please the court' },
    { segmentIndex: 0, revision: 2, text: 'May it please the court, I appear today' },
  ]), 'May it please the court, I appear today Counsel');
});

test('progressive speech does not overwrite a user-edited draft', () => {
  assert.deepEqual(applyProgressiveTranscript({ baseDraft: 'Draft:', speech: 'new words', currentDraft: 'My edits', lastAutoDraft: 'Draft:' }), {
    draft: 'My edits', lastAutoDraft: 'Draft: new words', pendingSpeech: 'new words',
  });
});

test('expected no-speech responses are ignored while other errors remain recoverable', () => {
  assert.equal(isExpectedNoSpeechError({ status: 422, message: 'No English speech was detected' }), true);
  assert.equal(isExpectedNoSpeechError({ status: 500, message: 'Model unavailable' }), false);
});


