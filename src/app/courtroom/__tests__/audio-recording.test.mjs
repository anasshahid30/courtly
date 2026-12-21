import test from 'node:test';
import assert from 'node:assert/strict';
import { selectAudioRecordingMimeType, supportsAudioRecording } from '../audio-recording.mjs';

test('selects the first supported browser recording format', () => {
  const recorder = { isTypeSupported: (type) => type === 'audio/webm' };
  assert.equal(selectAudioRecordingMimeType(recorder), 'audio/webm');
});

test('uses browser default when no explicit recording format is supported', () => {
  assert.equal(selectAudioRecordingMimeType({ isTypeSupported: () => false }), '');
  assert.equal(selectAudioRecordingMimeType(undefined), '');
});

test('requires both MediaRecorder and microphone capture support', () => {
  assert.equal(supportsAudioRecording({ MediaRecorder: function MediaRecorder() {}, navigator: { mediaDevices: { getUserMedia() {} } } }), true);
  assert.equal(supportsAudioRecording({ navigator: { mediaDevices: { getUserMedia() {} } } }), false);
  assert.equal(supportsAudioRecording({ MediaRecorder: function MediaRecorder() {}, navigator: {} }), false);
});
